"""Plagiarism tests.

CLAUDE.md required: "plagiarism match above threshold is flagged".
"""

from __future__ import annotations

from src.config import ClientConfig
from src.pipeline import PipelineDeps, run_pipeline
from src.plagiarism import PlagiarismCheck, StubPlagiarismClient
from tests.fixtures import sample_brief
from tests.fixtures.fakes import make_blog_response


def test_stub_plagiarism_flags_above_threshold() -> None:
    stub = StubPlagiarismClient(flagged_substring="audit rate was 0.38%")
    body = "Some text. The IRS audit rate was 0.38% in 2024."
    result: PlagiarismCheck = stub.check(body, threshold_percent=10)
    assert not result.clean
    assert result.matches
    assert result.matches[0].percent_matched > 10


def test_pipeline_flags_plagiarism_and_skips_assembly(
    pipeline_deps: PipelineDeps,
    fintech_client: ClientConfig,
    fake_anthropic,
) -> None:
    """REQUIRED by CLAUDE.md §9: pipeline routes flagged drafts to human review, not Google Docs."""
    fake_anthropic.queue(make_blog_response())
    pipeline_deps.plagiarism = StubPlagiarismClient(flagged_substring="audit rate was 0.38%")
    res = run_pipeline(
        client=fintech_client,
        brief=sample_brief("fintech_demo", fmt="blog"),
        deps=pipeline_deps,
    )
    assert not res.ok
    assert res.assembled is None, "Flagged draft must NOT be saved to Google Doc"
    assert res.plagiarism is not None and not res.plagiarism.clean
    assert "human reviewer" in (res.flagged_reason or "").lower()


def test_pipeline_passes_plagiarism_when_clean(
    pipeline_deps: PipelineDeps,
    fintech_client: ClientConfig,
    fake_anthropic,
) -> None:
    fake_anthropic.queue(make_blog_response())
    res = run_pipeline(
        client=fintech_client,
        brief=sample_brief("fintech_demo", fmt="blog"),
        deps=pipeline_deps,
    )
    assert res.ok
    assert res.assembled is not None
    assert res.plagiarism is not None and res.plagiarism.clean
