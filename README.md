# HOA Simplified — DataHub & One-Pager Generator

Consolidates three messy CSV exports into a clean, normalized **Supabase
(Postgres)** "DataHub" and generates an AI-assisted **one-page profile** for any
association, read live from the database. The one-pager runs as a CLI and as a
**FastAPI web app (deployed to Hugging Face Spaces)** with a custom UI and a
three-way design theme switcher (Classic Fintech / Minimalist / Corporate).

Built for the Summit Ridge Community Management case study (Tasks 1–3).

LLM: **Llama-3.3-70B-Instruct** (open-source) via the Hugging Face Inference API,
with a deterministic fallback when no token is present.

## Layout

```
dataset/                       source CSVs (hoas / board_members / vendors)
supabase/migrations/           0001_init_schema.sql  (Task 1 schema + view)
etl/
  normalize.py                 pure parsers: currency, dates, state, phone, bools
  dedup.py                     vendor canonicalization + served-HOA union
  load.py                      clean + idempotent load into Supabase  (Task 2)
generator/
  query.py                     live read of one association from Supabase
  llm.py                       deterministic findings + LLM summary  (Task 3)
  template.html                Jinja2 one-pager (CLI output)
  generate.py                  CLI entry point + build_context()
web/
  main.py                      FastAPI app (reuses generator.build_context)
  templates/index.html         themed shell (header, theme switcher, controls)
  templates/onepager.html      server-rendered one-pager fragment
Dockerfile                     HF Spaces (Docker SDK) image for the web app
out/                           generated one-pagers (HTML / PDF)
docs/rationale.docx            schema + cleaning rationale (Task 1/2 writeup)
```

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then fill in Supabase + Anthropic values
```

`.env` keys (see `.env.example`): `SUPABASE_DB_URL` (direct Postgres URI) is
required for the ETL and generator; `HF_TOKEN` is optional (the summary falls
back to deterministic prose without it) and also used to deploy the web app.

## Run

```bash
# 1. Apply the schema (Supabase SQL editor, or psql / supabase db push)
psql "$SUPABASE_DB_URL" -f supabase/migrations/0001_init_schema.sql

# 2. Clean + load the CSVs  (truncate+reload; safe to re-run)
python -m etl.load                 # add --dry-run to preview without writing

# 3. Generate a one-pager (reads live from Supabase)
python -m generator.generate SR-04 --pdf
python -m generator.generate --list      # see available codes

# 4. Run the web app locally, or deploy it
uvicorn web.main:app --reload --port 7860   # FastAPI app at http://localhost:7860
python app.py                                # legacy Gradio app (optional)
python -m deploy.deploy_hf hoa-simplified --public  # deploy to HF Spaces (Docker)
```

The web app supports deep links: `…/?code=SR-04` renders that profile directly.

Outputs land in `out/` as `<HOA_CODE>.html` (and `.pdf` with `--pdf`; PDF needs
the Pango system library, e.g. `brew install pango`).

## Design highlights

- **Schema:** normalized 3NF — `associations`, `board_members`, `vendors`, and a
  `association_vendors` junction for the many-to-many (prospects = zero links).
  Money as `numeric`, dates as `date`, enumerated fields guarded by `CHECK`s.
- **Cleaning is auditable:** ambiguous/lossy decisions are recorded in
  `data_quality_flags` (e.g. `$0`/`TBD` reserves, month-only study dates, merged
  vendor variants) — flagged, not silently "fixed".
- **Vendor dedup:** union-find over normalized email + phone digits + suffix-
  stripped name; merges variants (e.g. "Bright Path Landscaping" ×3) while
  unioning the HOAs each row served.
- **One-pager:** deterministic "areas to watch" always compute; Claude only
  writes the prose, constrained to the facts we pass it. Missing data renders as
  clear "not on file" text, never blanks.

See `docs/rationale.docx` for the full schema and cleaning rationale, including
where and how AI tools were used.
