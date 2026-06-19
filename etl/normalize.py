"""Pure parsing / normalization helpers for the HOA DataHub ETL.

Every function is side-effect free and returns a (value, flag) shape where a
flag is warranted, so the loader can record what was *flagged* vs silently
fixed. "Silent" cosmetic fixes (lower-casing an email, trimming whitespace,
stripping a '$') are not flagged; ambiguous or lossy decisions are.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Optional, Tuple

# ---------------------------------------------------------------------------
# Generic blanks
# ---------------------------------------------------------------------------
_NULL_TOKENS = {"", "n/a", "na", "none", "null", "tbd", "-", "—"}


def is_blank(value) -> bool:
    """True for None, NaN, empty, or sentinel 'no value' tokens."""
    if value is None:
        return True
    s = str(value).strip().lower()
    return s in _NULL_TOKENS or s == "nan"


def clean_str(value) -> Optional[str]:
    """Trim a string; return None if blank."""
    if is_blank(value):
        return None
    return str(value).strip()


# ---------------------------------------------------------------------------
# Money:  "$285.00", "310", "$0", "61,200", "$142,500"  ->  Decimal-ish float
# ---------------------------------------------------------------------------
def parse_money(value) -> Optional[float]:
    if is_blank(value):
        return None
    s = str(value).strip().replace("$", "").replace(",", "").strip()
    if s == "":
        return None
    try:
        return round(float(s), 2)
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# State:  CA / Calif. / California  ->  'CA'
# ---------------------------------------------------------------------------
_STATE_MAP = {
    "ca": "CA", "calif": "CA", "calif.": "CA", "california": "CA",
}


def parse_state(value) -> Optional[str]:
    if is_blank(value):
        return None
    key = str(value).strip().lower().rstrip(".")
    return _STATE_MAP.get(key, _STATE_MAP.get(key + ".", str(value).strip().upper()[:2]))


# ---------------------------------------------------------------------------
# Fiscal year end month:  "December" / "12" / "June"  ->  1..12
# ---------------------------------------------------------------------------
_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
}
_MONTHS_ABBR = {m[:3]: n for m, n in _MONTHS.items()}


def parse_month(value) -> Optional[int]:
    if is_blank(value):
        return None
    s = str(value).strip().lower()
    if s.isdigit():
        n = int(s)
        return n if 1 <= n <= 12 else None
    return _MONTHS.get(s) or _MONTHS_ABBR.get(s[:3])


# ---------------------------------------------------------------------------
# Integers (unit_count)
# ---------------------------------------------------------------------------
def parse_int(value) -> Optional[int]:
    if is_blank(value):
        return None
    s = str(value).strip().replace(",", "")
    try:
        return int(float(s))
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Booleans:  Yes / Y / yes / No / no / blank
# ---------------------------------------------------------------------------
def parse_bool(value) -> Optional[bool]:
    if is_blank(value):
        return None
    s = str(value).strip().lower()
    if s in {"yes", "y", "true", "t", "1"}:
        return True
    if s in {"no", "n", "false", "f", "0"}:
        return False
    return None


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------
def parse_email(value) -> Optional[str]:
    if is_blank(value):
        return None
    return str(value).strip().lower()


# ---------------------------------------------------------------------------
# Dates:  multi-format, returns (date_or_None, precision)
#   precision == 'day'   full date known
#   precision == 'month' only month/year known -> day defaulted to the 1st
# Supported: 2023-04-12 | 01/01/2025 (MM/DD/YYYY) | 04/2022 | March 2024
# ---------------------------------------------------------------------------
def parse_date(value) -> Tuple[Optional[date], Optional[str]]:
    if is_blank(value):
        return None, None
    s = str(value).strip()

    # ISO full date: 2023-04-12
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        y, mo, d = map(int, m.groups())
        return _safe_date(y, mo, d), "day"

    # US full date: MM/DD/YYYY  (01/01/2025)
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        mo, d, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return _safe_date(y, mo, d), "day"

    # Month/year only: MM/YYYY  (04/2022)
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", s)
    if m:
        mo, y = int(m.group(1)), int(m.group(2))
        return _safe_date(y, mo, 1), "month"

    # ISO month only: 2022-04
    m = re.fullmatch(r"(\d{4})-(\d{2})", s)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        return _safe_date(y, mo, 1), "month"

    # Text month + year: "March 2024"
    m = re.fullmatch(r"([A-Za-z]+)\s+(\d{4})", s)
    if m:
        mo = parse_month(m.group(1))
        if mo:
            return _safe_date(int(m.group(2)), mo, 1), "month"

    return None, None


def _safe_date(y: int, mo: int, d: int) -> Optional[date]:
    try:
        return date(y, mo, d)
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Phone:  "(555) 201-3344" | "555-201-3344" | "5558801290" | "555 909 4521"
#   digits()      -> canonical comparison key (digits only)
#   format_phone  -> canonical display "(555) 201-3344"
# ---------------------------------------------------------------------------
def phone_digits(value) -> Optional[str]:
    if is_blank(value):
        return None
    digits = re.sub(r"\D", "", str(value))
    return digits or None


def format_phone(value) -> Optional[str]:
    digits = phone_digits(value)
    if not digits:
        return None
    if len(digits) == 10:
        return f"({digits[0:3]}) {digits[3:6]}-{digits[6:10]}"
    if len(digits) == 11 and digits[0] == "1":
        d = digits[1:]
        return f"({d[0:3]}) {d[3:6]}-{d[6:10]}"
    return digits  # unexpected length: keep digits rather than misformat


# ---------------------------------------------------------------------------
# HOA-code list cell:  "SR-01; SR-04; SR-10"  ->  ['SR-01','SR-04','SR-10']
# ---------------------------------------------------------------------------
def parse_hoa_codes(value) -> list:
    if is_blank(value):
        return []
    parts = re.split(r"[;,]", str(value))
    return [p.strip().upper() for p in parts if p.strip()]
