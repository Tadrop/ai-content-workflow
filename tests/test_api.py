"""FastAPI endpoint tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from src.api import create_app
from src.pipeline import PipelineDeps
from tests.fixtures.fakes import make_blog_response


def test_health_endpoint() -> None:
    app = create_app()
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_index_serves_form_with_banner_notice() -> None:
    app = create_app()
    client = TestClient(app)
    r = client.get("/")
    assert r.status_code == 200
    assert "AI FIRST-DRAFT" in r.text


def test_submit_brief_runs_pipeline(pipeline_deps: PipelineDeps, fake_anthropic) -> None:
    fake_anthropic.queue(make_blog_response())
    app = create_app(deps=pipeline_deps)
    client = TestClient(app)
    r = client.post(
        "/api/briefs",
        json={
            "client_id": "fintech_demo",
            "topic": "How to prepare for an audit",
            "format": "blog",
            "keyword": "audit preparation",
            "length": "1500 words",
            "audience": "small business owners",
            "cta": "Book a consult",
            "brief_notes": "",
        },
    )
    assert r.status_code == 200, r.text
    payload = r.json()
    assert payload["ok"] is True
    assert payload["banner"] == "AI FIRST-DRAFT — INTERNAL REVIEW ONLY"
    assert payload["assembled_location"]


def test_submit_brief_404s_on_unknown_client(pipeline_deps: PipelineDeps) -> None:
    app = create_app(deps=pipeline_deps)
    client = TestClient(app)
    r = client.post(
        "/api/briefs",
        json={
            "client_id": "does_not_exist",
            "topic": "anything",
            "format": "blog",
            "keyword": "anything",
            "length": "1000 words",
            "audience": "anyone",
        },
    )
    assert r.status_code == 404
