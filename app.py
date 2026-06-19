"""HOA Simplified — one-pager web app (Gradio).

Pick an association; the app reads it LIVE from Supabase, computes the
deterministic 'areas to watch', asks an open-source LLM (Llama-3.3-70B via the
Hugging Face Inference API) for the prose summary, and renders the one-pager
inline. Download the HTML for a portable copy.

Runs locally (`python app.py`) and on Hugging Face Spaces unchanged. Secrets
(SUPABASE_DB_URL, HF_TOKEN, optional LLM_MODEL) come from the environment / .env
locally and from Space secrets when deployed.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import gradio as gr

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

from generator.generate import build_context, render_html
from generator.query import fetch_association, list_associations

INTRO = """
# 🏘️ HOA Simplified — One-Pager Generator
Live profiles from the Supabase **DataHub**. Pick an association to generate its
one-page summary, including an LLM-written *areas to watch* section.
"""


def _choices():
    try:
        return [f"{code} — {name}" for code, name in list_associations()]
    except Exception as exc:
        return [f"(could not load list: {exc})"]


def generate(selection: str):
    if not selection or "—" not in selection:
        return "<p>Select an association above.</p>", gr.update(visible=False)
    code = selection.split("—")[0].strip()
    profile = fetch_association(code)
    if profile is None:
        return f"<p>No association found for {code}.</p>", gr.update(visible=False)
    html = render_html(build_context(profile))

    tmp = Path(tempfile.gettempdir()) / f"{code}.html"
    tmp.write_text(html, encoding="utf-8")
    # show inside an iframe so the one-pager's own CSS is fully isolated
    srcdoc = html.replace('"', "&quot;")
    iframe = (f'<iframe srcdoc="{srcdoc}" style="width:100%;height:1100px;'
              f'border:1px solid #d2dae2;border-radius:6px;background:#fff"></iframe>')
    return iframe, gr.update(value=str(tmp), visible=True)


with gr.Blocks(title="HOA Simplified", theme=gr.themes.Soft()) as demo:
    gr.Markdown(INTRO)
    with gr.Row():
        dd = gr.Dropdown(choices=_choices(), label="Association", scale=4)
        btn = gr.Button("Generate", variant="primary", scale=1)
    download = gr.File(label="Download HTML", visible=False)
    out = gr.HTML()

    btn.click(generate, inputs=dd, outputs=[out, download])
    dd.change(generate, inputs=dd, outputs=[out, download])

if __name__ == "__main__":
    demo.launch()
