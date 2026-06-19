---
title: HOA Simplified One-Pager
emoji: 🏘️
colorFrom: blue
colorTo: indigo
sdk: gradio
sdk_version: 6.19.0
app_file: app.py
pinned: false
short_description: Live HOA one-pager profiles from a Supabase DataHub
---

# HOA Simplified — One-Pager Generator

Generates a one-page profile for any homeowners' association, read **live** from
a Supabase Postgres DataHub, with an LLM-written *areas to watch* section
(Llama-3.3-70B via the Hugging Face Inference API).

Part of the Summit Ridge Community Management case study (Tasks 1–3).

## Configuration (Space secrets)

| Secret | Purpose |
|---|---|
| `SUPABASE_DB_URL` | Postgres connection string to the DataHub |
| `HF_TOKEN` | Hugging Face token for LLM inference |
| `LLM_MODEL` | (optional) override the default model |
