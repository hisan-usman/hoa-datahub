"""'Summary / areas to watch' generation.

Two layers:
  1. compute_watch_items()  — deterministic, rule-based findings derived from the
     structured fields. These ALWAYS run (no network, no key) so the one-pager is
     useful and correct even offline.
  2. generate_summary()     — sends the structured facts + findings to an
     open-source LLM via the Hugging Face Inference API (default
     meta-llama/Llama-3.3-70B-Instruct) to produce a short, readable paragraph.
     If HF_TOKEN is not set (or the call fails), it falls back to a deterministic
     prose rendering of the same findings, so the generator never hard-fails.

The LLM is given ONLY the structured facts we computed and is instructed not to
invent numbers — its job is wording, not analysis.
"""
from __future__ import annotations

import os
from datetime import date
from typing import List

CORE_ROLES = ["President", "Vice President", "Treasurer", "Secretary"]

# Heuristic threshold for "thin" reserve funding for these small HOAs.
# Transparent rule of thumb, not an accounting standard.
LOW_RESERVE_PER_UNIT = 1000.0


def _today() -> date:
    return date.today()


def compute_watch_items(p: dict) -> List[str]:
    """Deterministic findings from the structured profile."""
    items: List[str] = []

    # --- reserves / reserve study ---
    if not p.get("has_reserve_study") or p.get("last_reserve_study") is None:
        items.append("No reserve study on file — funding adequacy is unverified.")
    if p.get("reserve_balance") is None:
        items.append("Reserve balance is unknown (was missing/TBD in the source data).")
    elif float(p["reserve_balance"]) == 0:
        items.append("Reserve balance is $0 — no reserve cushion for major repairs.")
    elif p.get("unit_count"):
        per_unit = float(p["reserve_balance"]) / int(p["unit_count"])
        if per_unit < LOW_RESERVE_PER_UNIT:
            items.append(
                f"Low reserve funding: about ${per_unit:,.0f} per unit "
                f"(${float(p['reserve_balance']):,.0f} across {p['unit_count']} units)."
            )

    # --- board completeness ---
    roles_present = {b.get("role") for b in p.get("board_members") or []}
    missing = [r for r in CORE_ROLES if r not in roles_present]
    if missing:
        items.append("Incomplete board — missing: " + ", ".join(missing) + ".")

    # all terms expired?
    today = _today()
    members = p.get("board_members") or []
    if members:
        def expired(b):
            te = b.get("term_end")
            te = _as_date(te)
            return te is not None and te < today
        if all(expired(b) for b in members):
            items.append("Every board term on file has expired — roster may be out of date.")

    # missing contact info
    no_email = [b["full_name"] for b in members if not b.get("email")]
    if no_email:
        items.append(f"{len(no_email)} board member(s) have no email on file.")
    if not p.get("board_email"):
        items.append("No association-level board email on file.")

    # --- vendors ---
    vendors = p.get("vendors") or []
    if not vendors:
        items.append("No vendors are linked to this association.")
    else:
        no_coi = [v["vendor_name"] for v in vendors if not v.get("coi_on_file")]
        if no_coi:
            items.append(
                f"{len(no_coi)} vendor(s) without a Certificate of Insurance on file: "
                + ", ".join(no_coi) + "."
            )

    return items


def _as_date(v):
    if v is None:
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _facts_block(p: dict, items: List[str]) -> str:
    lines = [
        f"Association: {p.get('association_name')} ({p.get('hoa_code')})",
        f"Location: {p.get('city')}, {p.get('state')}",
        f"Units: {p.get('unit_count')}",
        f"Monthly dues: {p.get('monthly_dues')}",
        f"Reserve balance: {p.get('reserve_balance')}",
        f"Reserve study on file: {p.get('has_reserve_study')}",
        f"Board size: {len(p.get('board_members') or [])}",
        f"Vendor count: {len(p.get('vendors') or [])}",
        "",
        "Findings (already computed; do not invent others):",
    ]
    lines += [f"- {it}" for it in items] or ["- None; the profile looks complete."]
    return "\n".join(lines)


DEFAULT_MODEL = "meta-llama/Llama-3.3-70B-Instruct"
FALLBACK_MODEL = "meta-llama/Llama-3.1-8B-Instruct"


def generate_summary(p: dict, items: List[str]) -> str:
    """Return a short prose 'areas to watch' paragraph via an open-source LLM."""
    token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_API_KEY")
    facts = _facts_block(p, items)

    if not token:
        return _fallback_summary(p, items)

    prompt = (
        "You are writing the 'Summary / areas to watch' section of a one-page "
        "HOA profile for a community-management firm's internal use.\n\n"
        "Write 2-4 sentences of plain, professional prose. Base it ONLY on the "
        "facts and findings below — do not invent numbers, names, or issues. If "
        "there are no findings, say the profile looks complete and note one "
        "strength. Lead with the most material risk. No bullet points, no "
        "headers, no preamble like 'Here is'.\n\n"
        f"{facts}"
    )

    primary = os.environ.get("LLM_MODEL", DEFAULT_MODEL)
    for model in [primary, FALLBACK_MODEL]:
        try:
            from huggingface_hub import InferenceClient

            client = InferenceClient(api_key=token)
            resp = client.chat_completion(
                messages=[{"role": "user", "content": prompt}],
                model=model,
                max_tokens=300,
                temperature=0.3,
            )
            text = (resp.choices[0].message.content or "").strip()
            if text:
                return text
        except Exception:
            continue  # try fallback model, then deterministic prose

    return _fallback_summary(p, items)


def _fallback_summary(p: dict, items: List[str]) -> str:
    name = p.get("association_name") or p.get("hoa_code")
    if not items:
        return (f"{name} has a complete profile: reserves, board roster, and vendor "
                f"relationships are all on file with no gaps flagged.")
    lead = items[0]
    rest = items[1:]
    out = f"For {name}, the most pressing item is: {lead}"
    if rest:
        out += " Other items to watch: " + " ".join(rest)
    return out
