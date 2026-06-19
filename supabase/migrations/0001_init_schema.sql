-- =====================================================================
-- HOA Simplified DataHub — initial schema (Task 1)
-- Summit Ridge Community Management
--
-- Design notes:
--   * Surrogate bigint identity PKs everywhere; hoa_code kept as the
--     natural business key (unique) since the source data is keyed on it.
--   * No money or dates stored as text: numeric / date / smallint with CHECKs.
--   * Vendor <-> association is a true many-to-many via association_vendors,
--     so a vendor serves many HOAs, an HOA uses many vendors, and a
--     "prospect" vendor simply has zero junction rows (status = 'prospect').
--   * data_quality_flags records anything we flagged rather than silently
--     "fixed" (e.g. $0/TBD reserves, month-only study dates, missing emails,
--     merged vendor name/phone variants) so cleaning stays auditable.
--
-- Idempotent: safe to run multiple times.
-- =====================================================================

-- ---------------------------------------------------------------------
-- associations  (master list of HOAs)
-- ---------------------------------------------------------------------
create table if not exists public.associations (
    id                            bigint generated always as identity primary key,
    hoa_code                      text not null unique,
    association_name              text not null,
    city                          text,
    state                         char(2),                 -- normalized to 'CA'
    unit_count                    integer check (unit_count is null or unit_count >= 0),
    monthly_dues                  numeric(10,2) check (monthly_dues is null or monthly_dues >= 0),
    fiscal_year_end_month         smallint check (fiscal_year_end_month between 1 and 12),
    reserve_balance               numeric(14,2) check (reserve_balance is null or reserve_balance >= 0),
    last_reserve_study            date,
    last_reserve_study_precision  text check (last_reserve_study_precision in ('day','month')),
    has_reserve_study             boolean not null default false,
    board_email                   text,
    created_at                    timestamptz not null default now(),
    updated_at                    timestamptz not null default now()
);

comment on table  public.associations is 'Master list of HOAs (one row per association).';
comment on column public.associations.fiscal_year_end_month is 'Month (1-12) the fiscal year ends; e.g. "December"/"12" -> 12.';
comment on column public.associations.last_reserve_study_precision is 'day = full date known; month = only month/year known (day defaulted to 01).';

-- ---------------------------------------------------------------------
-- board_members  (roster per association)
-- ---------------------------------------------------------------------
create table if not exists public.board_members (
    id              bigint generated always as identity primary key,
    association_id  bigint not null references public.associations(id) on delete cascade,
    full_name       text not null,
    role            text check (role in (
                        'President','Vice President','Treasurer',
                        'Secretary','Member at Large')),
    email           text,
    term_start      date,
    term_end        date,                                  -- null = current / open-ended
    created_at      timestamptz not null default now(),
    -- collapses the exact duplicate source row (SR-01 Alex Tanaka):
    unique (association_id, full_name, role, term_start)
);

comment on table  public.board_members is 'Board members per association, keyed originally by hoa_code.';
comment on column public.board_members.term_end is 'NULL means the term is open-ended / current.';

create index if not exists idx_board_members_association on public.board_members(association_id);

-- ---------------------------------------------------------------------
-- vendors  (one row per real company after de-duplication)
-- ---------------------------------------------------------------------
create table if not exists public.vendors (
    id            bigint generated always as identity primary key,
    vendor_name   text not null,                           -- canonical display name
    trade         text,
    phone         text,                                    -- normalized '(555) 201-3344'
    email         text,
    coi_on_file   boolean,
    service_area  text,                                    -- union of merged rows
    status        text not null default 'active'
                    check (status in ('active','prospect')),
    created_at    timestamptz not null default now(),
    -- a real company is identified by its contact fingerprint; used for upsert.
    unique (email, phone, vendor_name)
);

comment on table  public.vendors is 'De-duplicated vendors. status=prospect means serves no HOA yet.';
comment on column public.vendors.coi_on_file is 'Certificate of Insurance on file; true if any source row indicated yes.';

-- ---------------------------------------------------------------------
-- association_vendors  (many-to-many junction)
-- ---------------------------------------------------------------------
create table if not exists public.association_vendors (
    association_id  bigint not null references public.associations(id) on delete cascade,
    vendor_id       bigint not null references public.vendors(id) on delete cascade,
    created_at      timestamptz not null default now(),
    primary key (association_id, vendor_id)
);

comment on table public.association_vendors is 'Which vendors serve which associations (many-to-many).';

create index if not exists idx_assoc_vendors_vendor on public.association_vendors(vendor_id);

-- ---------------------------------------------------------------------
-- data_quality_flags  (audit trail of issues flagged, not silently fixed)
-- ---------------------------------------------------------------------
create table if not exists public.data_quality_flags (
    id           bigint generated always as identity primary key,
    entity_type  text not null,        -- 'association' | 'board_member' | 'vendor'
    entity_key   text not null,        -- human-readable key (hoa_code, vendor_name, etc.)
    field        text,
    issue        text not null,        -- short machine-ish code, e.g. 'reserve_tbd'
    detail       text,                 -- human explanation
    raw_value    text,                 -- the original messy value
    created_at   timestamptz not null default now()
);

comment on table public.data_quality_flags is 'Issues surfaced during ingestion that were flagged rather than silently changed.';

create index if not exists idx_dqf_entity on public.data_quality_flags(entity_type, entity_key);

-- ---------------------------------------------------------------------
-- v_association_one_pager  (convenience view: structured profile per HOA)
-- Powers the Task 3 generator's structured read in one round trip.
-- ---------------------------------------------------------------------
create or replace view public.v_association_one_pager as
select
    a.*,
    coalesce(bm.board, '[]'::json)        as board_members,
    coalesce(ve.vendors, '[]'::json)      as vendors,
    coalesce(fl.flags, '[]'::json)        as quality_flags
from public.associations a
left join lateral (
    select json_agg(json_build_object(
               'full_name', b.full_name, 'role', b.role, 'email', b.email,
               'term_start', b.term_start, 'term_end', b.term_end)
           order by b.role) as board
    from public.board_members b
    where b.association_id = a.id
) bm on true
left join lateral (
    select json_agg(json_build_object(
               'vendor_name', v.vendor_name, 'trade', v.trade,
               'phone', v.phone, 'email', v.email,
               'coi_on_file', v.coi_on_file, 'service_area', v.service_area)
           order by v.trade, v.vendor_name) as vendors
    from public.association_vendors av
    join public.vendors v on v.id = av.vendor_id
    where av.association_id = a.id
) ve on true
left join lateral (
    select json_agg(json_build_object(
               'field', f.field, 'issue', f.issue,
               'detail', f.detail, 'raw_value', f.raw_value)) as flags
    from public.data_quality_flags f
    where f.entity_type = 'association' and f.entity_key = a.hoa_code
) fl on true;

comment on view public.v_association_one_pager is 'One association + board + vendors + flags as JSON; read by the one-pager generator.';
