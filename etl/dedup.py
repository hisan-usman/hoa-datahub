"""Vendor de-duplication.

A "real company" can appear multiple times in vendors_intake.csv with slightly
different names, phone formats, or suffixes, and serving different HOAs each
time. We collapse those into one canonical vendor while *unioning* the HOAs and
service areas each row served, and OR-ing the COI flag.

Matching strategy (in priority order, transitive via union-find):
  1. normalized email (strongest signal — same mailbox = same company)
  2. phone digits
  3. normalized name (suffixes like LLC/Inc./Co./Services stripped)

This catches the intended cases:
  * Bright Path Landscaping / "... LLC"  (same email + phone)
  * Coastline Plumbing  (same email, phone formatted 4 ways)
  * Reliable Electric / Reliable Electrical Services (same email + phone)
without over-merging genuinely distinct companies.
"""
from __future__ import annotations

import re
from typing import Dict, List

from .normalize import (
    clean_str,
    format_phone,
    parse_bool,
    parse_email,
    parse_hoa_codes,
    phone_digits,
)

_SUFFIXES = {"llc", "inc", "inc.", "co", "co.", "corp", "corp.",
             "ltd", "ltd.", "company", "services", "service", "svc"}


def normalize_name(name) -> str:
    """Lowercase, drop punctuation and trailing business suffixes for matching."""
    s = (clean_str(name) or "").lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    tokens = [t for t in s.split() if t and t not in _SUFFIXES]
    return " ".join(tokens)


class _UnionFind:
    def __init__(self) -> None:
        self.parent: Dict[int, int] = {}

    def find(self, x: int) -> int:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def dedupe_vendors(rows: List[dict]) -> List[dict]:
    """Collapse raw vendor rows into canonical vendor dicts.

    Each input row is the raw CSV record (string values). Returns a list of:
        {
          vendor_name, trade, phone, email, coi_on_file, service_area,
          status ('active'|'prospect'), serves_hoa_codes: [..],
          _source_names: [...]   # variants merged, for the audit flag
        }
    """
    uf = _UnionFind()
    email_key: Dict[str, int] = {}
    phone_key: Dict[str, int] = {}
    name_key: Dict[str, int] = {}

    for i, r in enumerate(rows):
        uf.find(i)
        email = parse_email(r.get("email"))
        phone = phone_digits(r.get("phone"))
        nname = normalize_name(r.get("vendor_name"))

        if email:
            if email in email_key:
                uf.union(email_key[email], i)
            else:
                email_key[email] = i
        if phone:
            if phone in phone_key:
                uf.union(phone_key[phone], i)
            else:
                phone_key[phone] = i
        if nname:
            if nname in name_key:
                uf.union(name_key[nname], i)
            else:
                name_key[nname] = i

    # group rows by canonical root
    groups: Dict[int, List[int]] = {}
    for i in range(len(rows)):
        groups.setdefault(uf.find(i), []).append(i)

    canonical: List[dict] = []
    for members in groups.values():
        members_rows = [rows[i] for i in members]
        canonical.append(_merge_group(members_rows))
    # stable order by name for deterministic loads
    canonical.sort(key=lambda v: (v["vendor_name"] or "").lower())
    return canonical


def _merge_group(group: List[dict]) -> dict:
    # canonical name: prefer the longest variant (usually the most complete,
    # e.g. "Bright Path Landscaping LLC" beats "Bright Path Landscaping") —
    # but we keep all variants in _source_names for the audit flag.
    names = [clean_str(r.get("vendor_name")) for r in group if clean_str(r.get("vendor_name"))]
    canonical_name = max(names, key=len) if names else None

    trade = next((clean_str(r.get("trade")) for r in group if clean_str(r.get("trade"))), None)
    email = next((parse_email(r.get("email")) for r in group if parse_email(r.get("email"))), None)
    phone = next((format_phone(r.get("phone")) for r in group if format_phone(r.get("phone"))), None)

    # COI: true if ANY source row says yes; else false if any says no; else None
    coi_vals = [parse_bool(r.get("coi_on_file")) for r in group]
    if any(v is True for v in coi_vals):
        coi = True
    elif any(v is False for v in coi_vals):
        coi = False
    else:
        coi = None

    # union of service areas
    areas = set()
    for r in group:
        a = clean_str(r.get("service_area"))
        if a:
            for part in re.split(r"[,;]", a):
                if part.strip():
                    areas.add(part.strip())
    service_area = ", ".join(sorted(areas)) if areas else None

    # union of served HOA codes
    hoa_codes = set()
    for r in group:
        hoa_codes.update(parse_hoa_codes(r.get("serves_hoa_codes")))

    status = "active" if hoa_codes else "prospect"

    return {
        "vendor_name": canonical_name,
        "trade": trade,
        "phone": phone,
        "email": email,
        "coi_on_file": coi,
        "service_area": service_area,
        "status": status,
        "serves_hoa_codes": sorted(hoa_codes),
        "_source_names": sorted(set(names)),
        "_merged_count": len(group),
    }
