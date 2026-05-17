"""FastAPI app for brief submission.

Two endpoints:
- GET /  -> minimal HTML form
- POST /api/briefs -> JSON in, runs pipeline, JSON out
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from src.api.schemas import BriefInput
from src.config import load_client_config
from src.logging_util import configure_logging, get_logger
from src.pipeline import PipelineDeps, run_pipeline

logger = get_logger(__name__)


_FORM_HTML = """<!doctype html>
<html><head><meta charset="utf-8"><title>Northstar Content Brief</title>
<style>
  body { font: 15px/1.5 system-ui, sans-serif; max-width: 720px; margin: 2em auto; padding: 0 1em; color: #222; }
  h1 { margin-bottom: 0.2em; }
  small { color: #666; }
  label { display: block; margin-top: 1em; font-weight: 600; }
  input, select, textarea { width: 100%; padding: 0.5em; border: 1px solid #bbb; border-radius: 4px; font: inherit; }
  textarea { min-height: 5em; }
  button { margin-top: 1.5em; padding: 0.6em 1.4em; background: #1f6feb; color: white; border: 0; border-radius: 4px; font-weight: 600; cursor: pointer; }
  .banner { background: #fff7d6; border: 1px solid #d4b900; padding: 0.6em 1em; border-radius: 4px; margin-bottom: 1.5em; }
</style></head>
<body>
<h1>Northstar Content Brief</h1>
<p class="banner">All output is labelled <b>AI FIRST-DRAFT — INTERNAL REVIEW ONLY</b> and saved for a human writer/editor to refine. Nothing is published automatically.</p>
<form method="post" action="/briefs" enctype="application/json" id="f">
  <label>Client ID<input name="client_id" required></label>
  <label>Topic<input name="topic" required></label>
  <label>Format
    <select name="format"><option value="blog">Blog post</option><option value="email">Email sequence</option><option value="landing">Landing page</option></select>
  </label>
  <label>Target keyword<input name="keyword" required></label>
  <label>Target length <small>(e.g. "1500 words" or "3 emails")</small><input name="length" required></label>
  <label>Audience<input name="audience" required></label>
  <label>CTA<input name="cta"></label>
  <label>Brief notes <small>(context, sources to reference, tone notes)</small><textarea name="brief_notes"></textarea></label>
  <button type="submit">Generate first draft</button>
</form>
<script>
document.getElementById('f').addEventListener('submit', async e => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.target).entries());
  const r = await fetch('/api/briefs', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(data)});
  const j = await r.json();
  document.body.insertAdjacentHTML('beforeend', '<pre style="background:#f4f4f4;padding:1em;margin-top:2em;white-space:pre-wrap">' + JSON.stringify(j, null, 2) + '</pre>');
});
</script>
</body></html>
"""


def create_app(deps: PipelineDeps | None = None) -> FastAPI:
    """Factory so tests can inject a PipelineDeps stub."""
    configure_logging()
    app = FastAPI(title="Northstar Content Workflow")

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return _FORM_HTML

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/briefs")
    def submit_brief(brief: BriefInput) -> dict[str, Any]:
        try:
            client = load_client_config(brief.client_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        result = run_pipeline(client=client, brief=brief.to_brief_dict(), deps=deps)
        return {
            "ok": result.ok,
            "iterations": result.iterations,
            "validator_history": result.validator_history,
            "low_confidence": result.low_confidence,
            "flagged_reason": result.flagged_reason,
            "assembled_location": result.assembled.location if result.assembled else None,
            "banner": result.assembled.banner if result.assembled else None,
        }

    return app


app = create_app()
