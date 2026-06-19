"""HOA one-pager generator (Task 3).

Usage:
    python -m generator.generate SR-04            # -> out/SR-04.html
    python -m generator.generate SR-04 --pdf      # -> out/SR-04.html + .pdf
    python -m generator.generate 7                # by numeric id
    python -m generator.generate --list           # list available hoa_codes

Reads LIVE from Supabase (via generator.query), computes deterministic "areas
to watch", asks Claude for the prose summary (falls back if no key), and renders
a styled one-page HTML profile (optionally a PDF via WeasyPrint). Handles missing
/ messy data gracefully — gaps render as clear "not on file" text, never blanks.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import llm
from .query import fetch_association, list_codes

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*_a, **_k):
        return False

TEMPLATE_DIR = Path(__file__).resolve().parent
OUT_DIR = TEMPLATE_DIR.parent / "out"
MONTHS = ["", "January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


# ---------------------------------------------------------------------------
# Presentation formatting (graceful on missing data)
# ---------------------------------------------------------------------------
def fmt_money(v) -> str:
    if v is None:
        return "Not on file"
    return f"${float(v):,.2f}"


def fmt_int(v) -> str:
    return "Not on file" if v is None else f"{int(v):,}"


def fmt_month(v) -> str:
    return "Not on file" if not v else MONTHS[int(v)]


def fmt_study_date(p: dict) -> str:
    d = _as_date(p.get("last_reserve_study"))
    if d is None:
        return "Reserve study: not on file"
    if p.get("last_reserve_study_precision") == "month":
        return f"Reserve study: {MONTHS[d.month]} {d.year} (approx.)"
    return f"Reserve study: {d.strftime('%B %-d, %Y')}"


def fmt_term(b: dict, today: date):
    start = _as_date(b.get("term_start"))
    end = _as_date(b.get("term_end"))
    start_s = start.strftime("%b %Y") if start else "?"
    if end is None:
        return f"{start_s} – present", False
    expired = end < today
    return f"{start_s} – {end.strftime('%b %Y')}", expired


def _as_date(v):
    if v is None:
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def build_context(p: dict) -> dict:
    today = date.today()

    # board roster with current/expired markers
    roster = []
    for b in sorted(p.get("board_members") or [], key=lambda x: _role_order(x.get("role"))):
        term, expired = fmt_term(b, today)
        roster.append({
            "full_name": b.get("full_name"),
            "role": b.get("role") or "—",
            "email": b.get("email") or "no email on file",
            "term": term,
            "expired": expired,
        })

    # vendor summary: count by trade + list
    vendors = p.get("vendors") or []
    trade_counts = Counter(v.get("trade") or "Other" for v in vendors)
    vendor_list = sorted(vendors, key=lambda v: (v.get("trade") or "", v.get("vendor_name") or ""))

    watch_items = llm.compute_watch_items(p)
    summary = llm.generate_summary(p, watch_items)

    reserve_per_unit = None
    if p.get("reserve_balance") is not None and p.get("unit_count"):
        reserve_per_unit = float(p["reserve_balance"]) / int(p["unit_count"])

    return {
        "p": p,
        "generated_on": today.strftime("%B %-d, %Y"),
        "identity": {
            "name": p.get("association_name") or p.get("hoa_code"),
            "code": p.get("hoa_code"),
            "location": ", ".join(x for x in [p.get("city"), p.get("state")] if x) or "Not on file",
            "units": fmt_int(p.get("unit_count")),
        },
        "financial": {
            "dues": fmt_money(p.get("monthly_dues")),
            "fye": fmt_month(p.get("fiscal_year_end_month")),
            "reserve": fmt_money(p.get("reserve_balance")),
            "reserve_per_unit": (f"${reserve_per_unit:,.0f}/unit"
                                 if reserve_per_unit is not None else "—"),
            "study_status": fmt_study_date(p),
            "board_email": p.get("board_email") or "Not on file",
        },
        "roster": roster,
        "trade_counts": sorted(trade_counts.items()),
        "vendor_list": vendor_list,
        "vendor_total": len(vendors),
        "watch_items": watch_items,
        "summary": summary,
        "flags": p.get("quality_flags") or [],
    }


def _role_order(role: Optional[str]) -> int:
    order = {"President": 0, "Vice President": 1, "Treasurer": 2,
             "Secretary": 3, "Member at Large": 4}
    return order.get(role or "", 9)


# ---------------------------------------------------------------------------
def render_html(ctx: dict) -> str:
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=select_autoescape(["html"]),
    )
    return env.get_template("template.html").render(**ctx)


def main():
    ap = argparse.ArgumentParser(description="Generate an HOA one-pager from Supabase.")
    ap.add_argument("identifier", nargs="?", help="hoa_code (e.g. SR-04) or numeric id")
    ap.add_argument("--pdf", action="store_true", help="also render a PDF (WeasyPrint)")
    ap.add_argument("--list", action="store_true", help="list available hoa_codes")
    ap.add_argument("--out", default=str(OUT_DIR), help="output directory")
    args = ap.parse_args()
    load_dotenv()

    if args.list:
        for c in list_codes():
            print(c)
        return
    if not args.identifier:
        ap.error("provide an hoa_code/id, or use --list")

    profile = fetch_association(args.identifier)
    if profile is None:
        sys.exit(f"No association found for '{args.identifier}'. Try --list.")

    ctx = build_context(profile)
    html = render_html(ctx)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = profile["hoa_code"]
    html_path = out_dir / f"{stem}.html"
    html_path.write_text(html, encoding="utf-8")
    print(f"Wrote {html_path}")

    if args.pdf:
        try:
            from weasyprint import HTML
            pdf_path = out_dir / f"{stem}.pdf"
            HTML(string=html, base_url=str(TEMPLATE_DIR)).write_pdf(str(pdf_path))
            print(f"Wrote {pdf_path}")
        except Exception as exc:
            print(f"PDF render skipped ({exc}). HTML is still available.", file=sys.stderr)


if __name__ == "__main__":
    main()
