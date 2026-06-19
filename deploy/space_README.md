---
title: HOA Simplified One-Pager
emoji: 🏘️
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
short_description: Live HOA one-pager profiles from a Supabase DataHub
---

# HOA Simplified — One-Pager Generator

A FastAPI web app that generates a one-page profile for any homeowners'
association, read **live** from a Supabase Postgres DataHub, with an LLM-written
*areas to watch* section (Llama-3.3-70B via the Hugging Face Inference API) and a
three-way design theme switcher (Classic Fintech / Minimalist / Corporate).

Part of the Summit Ridge Community Management case study (Tasks 1–3).

## Configuration (Space secrets)

| Secret | Purpose |
|---|---|
| `SUPABASE_DB_URL` | Postgres pooler connection string (IPv4) to the DataHub |
| `HF_TOKEN` | Hugging Face token for LLM inference |
| `LLM_MODEL` | (optional) override the default model |
