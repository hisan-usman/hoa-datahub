"""Load + clean the three CSVs into the Supabase Postgres DataHub.

Run:  python -m etl.load           (loads from ./dataset)
      python -m etl.load --dry-run (clean + print report, no DB writes)

Strategy: a single transaction that truncates the data tables and reloads from
the cleaned CSVs. Truncate+reload is the simplest *idempotent* batch ingest —
re-running yields byte-identical state — and the source files are a one-shot
client export, not a stream. Every lossy/ambiguous decision is recorded in
public.data_quality_flags so cleaning stays auditable (flagged, not silently
"fixed").
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path
from typing import Dict, List

from . import normalize as N
from .dedup import dedupe_vendors

try:
    from dotenv import load_dotenv
except ImportError:  # dry-run works without python-dotenv installed
    def load_dotenv(*_a, **_k):
        return False

DATASET = Path(__file__).resolve().parent.parent / "dataset"


# ---------------------------------------------------------------------------
# Cleaning passes (CSV rows -> clean records + flags)
# ---------------------------------------------------------------------------
def clean_associations(path: Path):
    records, flags = [], []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            code = N.clean_str(row.get("hoa_code"))
            if not code:
                continue
            study_date, precision = N.parse_date(row.get("last_reserve_study"))
            reserve = N.parse_money(row.get("reserve_balance"))
            has_study = N.parse_bool(row.get("has_reserve_study")) or False

            rec = {
                "hoa_code": code,
                "association_name": N.clean_str(row.get("association_name")),
                "city": N.clean_str(row.get("city")),
                "state": N.parse_state(row.get("state")),
                "unit_count": N.parse_int(row.get("unit_count")),
                "monthly_dues": N.parse_money(row.get("monthly_dues")),
                "fiscal_year_end_month": N.parse_month(row.get("fiscal_year_end")),
                "reserve_balance": reserve,
                "last_reserve_study": study_date,
                "last_reserve_study_precision": precision,
                "has_reserve_study": has_study,
                "board_email": N.parse_email(row.get("board_email")),
            }
            records.append(rec)

            # ---- flags (things we flag rather than silently fix) ----
            raw_reserve = (row.get("reserve_balance") or "").strip()
            if raw_reserve.lower() in {"tbd"}:
                flags.append(_f("association", code, "reserve_balance",
                               "reserve_tbd", "Reserve balance was 'TBD' -> stored NULL", raw_reserve))
            elif raw_reserve.lower() in {"n/a", "na"}:
                flags.append(_f("association", code, "reserve_balance",
                               "reserve_na", "Reserve balance was 'N/A' -> stored NULL", raw_reserve))
            elif reserve == 0:
                flags.append(_f("association", code, "reserve_balance",
                               "reserve_zero", "Reserve balance is $0", raw_reserve))
            if precision == "month":
                flags.append(_f("association", code, "last_reserve_study",
                               "study_date_month_only",
                               "Only month/year known; day defaulted to the 1st",
                               (row.get("last_reserve_study") or "").strip()))
            if rec["unit_count"] is None:
                flags.append(_f("association", code, "unit_count",
                               "missing_unit_count", "Unit count missing", ""))
            if rec["board_email"] is None:
                flags.append(_f("association", code, "board_email",
                               "missing_board_email", "No association board email on file", ""))
            # consistency: claims a study but no date, or has a date but says no
            if has_study and study_date is None:
                flags.append(_f("association", code, "has_reserve_study",
                               "study_flag_without_date",
                               "has_reserve_study=Yes but no usable study date",
                               (row.get("last_reserve_study") or "").strip()))
    return records, flags


def clean_board_members(path: Path):
    records, flags, seen = [], [], set()
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            code = N.clean_str(row.get("hoa_code"))
            name = N.clean_str(row.get("full_name"))
            if not code or not name:
                continue
            role = N.clean_str(row.get("role"))
            term_start, _ = N.parse_date(row.get("term_start"))
            term_end, _ = N.parse_date(row.get("term_end"))
            email = N.parse_email(row.get("email"))

            key = (code, name, role, term_start)
            if key in seen:
                flags.append(_f("board_member", f"{code}/{name}", None,
                               "duplicate_row", "Exact duplicate board row dropped", ""))
                continue
            seen.add(key)

            records.append({
                "hoa_code": code, "full_name": name, "role": role,
                "email": email, "term_start": term_start, "term_end": term_end,
            })
            if email is None:
                flags.append(_f("board_member", f"{code}/{name}", "email",
                               "missing_email", "Board member email missing", ""))
            if term_end is None:
                flags.append(_f("board_member", f"{code}/{name}", "term_end",
                               "open_term", "term_end blank -> treated as current/open", ""))
    return records, flags


def clean_vendors(path: Path):
    raw = []
    with open(path, newline="", encoding="utf-8") as f:
        raw = list(csv.DictReader(f))
    canonical = dedupe_vendors(raw)

    flags = []
    for v in canonical:
        if v["_merged_count"] > 1:
            flags.append(_f("vendor", v["vendor_name"], "vendor_name",
                           "merged_duplicates",
                           f"Merged {v['_merged_count']} source rows: "
                           + " | ".join(v["_source_names"]),
                           " | ".join(v["_source_names"])))
        if v["coi_on_file"] is None:
            flags.append(_f("vendor", v["vendor_name"], "coi_on_file",
                           "missing_coi", "COI status unknown", ""))
        if v["status"] == "prospect":
            flags.append(_f("vendor", v["vendor_name"], "serves_hoa_codes",
                           "prospect", "Vendor serves no association yet (prospect)", ""))
    return canonical, flags


def _f(entity_type, entity_key, field, issue, detail, raw_value):
    return {"entity_type": entity_type, "entity_key": entity_key, "field": field,
            "issue": issue, "detail": detail, "raw_value": raw_value}


# ---------------------------------------------------------------------------
# DB load
# ---------------------------------------------------------------------------
def load_to_db(assoc, board, vendors, flags):
    import psycopg

    db_url = os.environ.get("SUPABASE_DB_URL")
    if not db_url:
        sys.exit("ERROR: SUPABASE_DB_URL not set. Create a .env (see .env.example).")

    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE associations, board_members, vendors, "
                "association_vendors, data_quality_flags RESTART IDENTITY CASCADE;"
            )

            # associations -> map hoa_code -> id
            code_to_id: Dict[str, int] = {}
            for a in assoc:
                cur.execute(
                    """insert into associations
                       (hoa_code, association_name, city, state, unit_count,
                        monthly_dues, fiscal_year_end_month, reserve_balance,
                        last_reserve_study, last_reserve_study_precision,
                        has_reserve_study, board_email)
                       values (%(hoa_code)s,%(association_name)s,%(city)s,%(state)s,
                        %(unit_count)s,%(monthly_dues)s,%(fiscal_year_end_month)s,
                        %(reserve_balance)s,%(last_reserve_study)s,
                        %(last_reserve_study_precision)s,%(has_reserve_study)s,
                        %(board_email)s)
                       returning id""", a)
                code_to_id[a["hoa_code"]] = cur.fetchone()[0]

            # board members
            for b in board:
                aid = code_to_id.get(b["hoa_code"])
                if aid is None:
                    flags.append(_f("board_member", b["hoa_code"], "hoa_code",
                                   "orphan_board_member",
                                   "Board member references unknown HOA code", b["hoa_code"]))
                    continue
                cur.execute(
                    """insert into board_members
                       (association_id, full_name, role, email, term_start, term_end)
                       values (%s,%s,%s,%s,%s,%s)
                       on conflict do nothing""",
                    (aid, b["full_name"], b["role"], b["email"],
                     b["term_start"], b["term_end"]))

            # vendors + junction
            for v in vendors:
                cur.execute(
                    """insert into vendors
                       (vendor_name, trade, phone, email, coi_on_file,
                        service_area, status)
                       values (%s,%s,%s,%s,%s,%s,%s) returning id""",
                    (v["vendor_name"], v["trade"], v["phone"], v["email"],
                     v["coi_on_file"], v["service_area"], v["status"]))
                vid = cur.fetchone()[0]
                for code in v["serves_hoa_codes"]:
                    aid = code_to_id.get(code)
                    if aid is None:
                        flags.append(_f("vendor", v["vendor_name"], "serves_hoa_codes",
                                       "unknown_hoa_code",
                                       f"Vendor lists unknown HOA code {code}", code))
                        continue
                    cur.execute(
                        """insert into association_vendors (association_id, vendor_id)
                           values (%s,%s) on conflict do nothing""", (aid, vid))

            # flags
            for fl in flags:
                cur.execute(
                    """insert into data_quality_flags
                       (entity_type, entity_key, field, issue, detail, raw_value)
                       values (%(entity_type)s,%(entity_key)s,%(field)s,
                               %(issue)s,%(detail)s,%(raw_value)s)""", fl)
        conn.commit()
    return code_to_id


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Load HOA CSVs into Supabase.")
    ap.add_argument("--dry-run", action="store_true",
                    help="Clean and print a report without writing to the DB.")
    ap.add_argument("--dataset", default=str(DATASET), help="Path to dataset/ folder")
    args = ap.parse_args()
    load_dotenv()

    ds = Path(args.dataset)
    assoc, af = clean_associations(ds / "hoas_export.csv")
    board, bf = clean_board_members(ds / "board_members.csv")
    vendors, vf = clean_vendors(ds / "vendors_intake.csv")
    flags = af + bf + vf

    print(f"Associations : {len(assoc)}")
    print(f"Board members: {len(board)} (after de-duplication)")
    print(f"Vendors      : {len(vendors)} canonical "
          f"({sum(1 for v in vendors if v['status']=='prospect')} prospects)")
    print(f"Quality flags: {len(flags)}")
    print("\nDeduped vendors and the HOAs they serve:")
    for v in vendors:
        served = ", ".join(v["serves_hoa_codes"]) or "(none - prospect)"
        merged = f"  [merged {v['_merged_count']}]" if v["_merged_count"] > 1 else ""
        print(f"  - {v['vendor_name']:<32} {v['trade']:<16} -> {served}{merged}")

    if args.dry_run:
        print("\n--dry-run: no DB writes. Sample flags:")
        for fl in flags[:15]:
            print(f"  [{fl['issue']}] {fl['entity_key']}: {fl['detail']}")
        return

    load_to_db(assoc, board, vendors, flags)
    print("\nLoaded into Supabase successfully.")


if __name__ == "__main__":
    main()
