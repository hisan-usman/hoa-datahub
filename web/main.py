"""HOA Simplified — FastAPI web app (Classic Fintech design + theme switcher).

Serves a custom single-page UI that reads live from Supabase and renders the
one-pager as a server-side HTML fragment (so the page's CSS-variable themes
restyle the whole report, including the print/PDF export). Reuses the existing
generator logic (generator.query + generator.generate.build_context), which in
turn calls the open-source LLM for the summary.

Run locally:  uvicorn web.main:app --reload --port 7860
"""
from __future__ import annotations

from pathlib import Path

from typing import Optional

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from markupsafe import Markup

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

from generator.generate import build_context
from generator.query import fetch_association, list_associations

BASE = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE / "templates"))

app = FastAPI(title="HOA Simplified")


def _render_fragment(request: Request, code: str) -> Optional[str]:
    """Build the one-pager fragment HTML for a code, or None if not found."""
    profile = fetch_association(code)
    if profile is None:
        return None
    ctx = build_context(profile)
    # short reserve-study value for the stat card (strip the "Reserve study: " prefix)
    ctx["study_short"] = ctx["financial"]["study_status"].replace("Reserve study: ", "")
    ctx["request"] = request
    return templates.get_template("onepager.html").render(ctx)


@app.get("/", response_class=HTMLResponse)
def index(request: Request, code: Optional[str] = None):
    try:
        assocs = [{"code": c, "name": n} for c, n in list_associations()]
        error = None
    except Exception as exc:
        assocs, error = [], str(exc)

    prerendered, selected = None, None
    if code and not error:
        frag = _render_fragment(request, code)
        if frag is not None:
            prerendered, selected = Markup(frag), code.strip().upper()

    # Render via get_template().render() (not TemplateResponse) so behaviour is
    # identical across Starlette versions, which differ on the TemplateResponse
    # argument order.
    html = templates.get_template("index.html").render({
        "request": request, "associations": assocs, "load_error": error,
        "prerendered": prerendered, "selected": selected,
    })
    return HTMLResponse(html)


@app.get("/onepager/{code}", response_class=HTMLResponse)
def onepager(request: Request, code: str):
    frag = _render_fragment(request, code)
    if frag is None:
        return HTMLResponse(
            f'<div class="op-empty">No association found for "{code}".</div>',
            status_code=404,
        )
    return HTMLResponse(frag)


@app.get("/healthz")
def healthz():
    try:
        n = len(list_associations())
        return JSONResponse({"ok": True, "associations": n})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)
