"""Live read of a single association's profile from Supabase.

Reads from the public.v_association_one_pager view (defined in the migration),
which assembles the association row plus its board roster, vendors (through the
junction), and data-quality flags as JSON in one round trip. This is a *live*
DB read — nothing comes from the CSVs or hardcoded values — so the one-pager
always reflects the current state of the DataHub.
"""
from __future__ import annotations

import os
import sys
from typing import Optional


def fetch_association(identifier: str) -> Optional[dict]:
    """Fetch one association profile by hoa_code (e.g. 'SR-04') or numeric id.

    Returns a dict with keys: the association columns plus board_members,
    vendors, quality_flags (lists). Returns None if not found.
    """
    import psycopg
    from psycopg.rows import dict_row

    db_url = os.environ.get("SUPABASE_DB_URL")
    if not db_url:
        sys.exit("ERROR: SUPABASE_DB_URL not set. Create a .env (see .env.example).")

    if identifier.isdigit():
        where, param = "id = %s", int(identifier)
    else:
        where, param = "hoa_code = %s", identifier.strip().upper()

    with psycopg.connect(db_url) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"select * from public.v_association_one_pager where {where}", (param,)
            )
            return cur.fetchone()


def list_codes() -> list:
    """Return all hoa_codes (for the CLI's listing / validation)."""
    return [c for c, _ in list_associations()]


def list_associations() -> list:
    """Return [(hoa_code, association_name), ...] ordered by code."""
    import psycopg

    db_url = os.environ.get("SUPABASE_DB_URL")
    if not db_url:
        sys.exit("ERROR: SUPABASE_DB_URL not set. Create a .env (see .env.example).")
    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute("select hoa_code, association_name from associations order by hoa_code")
            return [(r[0], r[1]) for r in cur.fetchall()]
