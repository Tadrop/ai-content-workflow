"""Pipeline orchestrator — including the self-annealing validator loop."""

from __future__ import annotations

from src.config import ClientConfig
from src.constants import AI_FIRSTDRAFT_BANNER
from src.pipeline import PipelineDeps, run_pipeline
from tests.fixtures import sample_brief
from tests.fixtures.fakes import (
    FakeAnthropicClient,
    make_blog_response,
)


def test_clean_first_attempt_assembles_and_returns_ok(
    pipeline_deps: PipelineDeps,
    fintech_client: ClientConfig,
    fake_anthropic: FakeAnthropicClient,
) -> None:
    fake_anthropic.queue(make_blog_response())
    res = run_pipeline(
        client=fintech_client,
        brief=sample_brief("fintech_demo", fmt="blog"),
        deps=pipeline_deps,
    )
    assert res.ok
    assert res.iterations == 1
    assert res.assembled is not None
    assert res.assembled.banner == AI_FIRSTDRAFT_BANNER
    assert len(res.validator_history) == 1


def test_self_annealing_loop_recovers_from_unsourced_stat(
    pipeline_deps: PipelineDeps,
    fintech_client: ClientConfig,
    fake_anthropic: FakeAnthropicClient,
) -> None:
    """First attempt has an unsourced stat; second attempt is clean.

    This is CLAUDE.md step 4 in motion at runtime: drafter produces, validators
    reject with feedback, drafter re-prompted with feedback (system blocks
    cached), passes. Pipeline returns ok=True after iteration 2.
    """
    fake_anthropic.queue(
        make_blog_response(include_unsourced_stat=True),  # round 1: rejected
        make_blog_response(),  # round 2: clean
    )
    res = run_pipeline(
        client=fintech_client,
        brief=sample_brief("fintech_demo", fmt="blog"),
        deps=pipeline_deps,
    )
    assert res.ok, res.flagged_reason
    assert res.iterations == 2
    assert res.validator_history[0]["source_ok"] is False
    assert res.validator_history[1]["source_ok"] is True

    # Confirm the second call carried validator feedback in its user turn.
    second_call = fake_anthropic.calls[1]
    second_user = second_call["messages"][0]["content"]
    assert "PRIOR DRAFT WAS REJECTED" in second_user
    assert "73%" in second_user


def test_self_annealing_loop_gives_up_after_max_attempts(
    pipeline_deps: PipelineDeps,
    fintech_client: ClientConfig,
    fake_anthropic: FakeAnthropicClient,
) -> None:
    """If every attempt still trips a validator, route to a human writer."""
    fake_anthropic.queue(
        make_blog_response(include_unsourced_stat=True),
        make_blog_response(include_unsourced_stat=True),
        make_blog_response(include_unsourced_stat=True),
    )
    res = run_pipeline(
        client=fintech_client,
        brief=sample_brief("fintech_demo", fmt="blog"),
        deps=pipeline_deps,
        max_iterations=3,
    )
    assert not res.ok
    assert res.iterations == 3
    assert res.assembled is None
    assert "Route to a human writer" in (res.flagged_reason or "")


def test_cold_start_flags_low_confidence(
    pipeline_deps: PipelineDeps,
    fintech_client: ClientConfig,
    fake_anthropic: FakeAnthropicClient,
) -> None:
    """Edge case from CLAUDE.md §4c: only 3 voice samples available."""
    # Override the seeded retriever with a new one that has only 3 samples.
    from src.voice import VoiceRetriever
    from src.voice.retriever import InMemoryVectorStore
    from tests.fixtures import fintech_voice_samples

    sparse_store = InMemoryVectorStore()
    sparse_voice = VoiceRetriever(store=sparse_store)
    sparse_voice.index_samples(fintech_client, fintech_voice_samples()[:3])
    pipeline_deps.voice = sparse_voice

    # Re-seed KB into the same fresh store using the same retriever's store.
    from tests.fixtures import fintech_kb_facts
    pipeline_deps.kb._store = sparse_store  # type: ignore[attr-defined]
    pipeline_deps.kb.index_facts(fintech_client, fintech_kb_facts())

    fake_anthropic.queue(make_blog_response())
    res = run_pipeline(
        client=fintech_client,
        brief=sample_brief("fintech_demo", fmt="blog"),
        deps=pipeline_deps,
    )
    assert res.ok
    assert res.low_confidence is True
    # Banner should still be present, with low-confidence sub-banner.
    from pathlib import Path

    body = Path(res.assembled.location).read_text(encoding="utf-8")
    assert AI_FIRSTDRAFT_BANNER in body
    assert "LOW-CONFIDENCE" in body
