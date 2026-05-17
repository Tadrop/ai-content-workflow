"""Voice-isolation tests.

CLAUDE.md required: "voice samples for client A do not leak into client B draft".

This is the P0 voice-bleed guard — exercises two angles:
  1. Retrieving for client A returns only client A's samples (namespace scoping).
  2. ClientConfig.assert_isolation refuses cross-client access.
"""

from __future__ import annotations

import pytest

from src.config import ClientConfig
from src.kb import KnowledgeBaseRetriever
from src.voice import VoiceRetriever


def test_voice_retrieval_is_namespace_scoped(
    seeded_retrievers: tuple[VoiceRetriever, KnowledgeBaseRetriever],
    fintech_client: ClientConfig,
    wellness_client: ClientConfig,
) -> None:
    voice, _ = seeded_retrievers
    fintech_hits = voice.retrieve(fintech_client, "audit preparation", top_k=10)
    wellness_hits = voice.retrieve(wellness_client, "audit preparation", top_k=10)

    fintech_ids = {h["id"] for h in fintech_hits}
    wellness_ids = {h["id"] for h in wellness_hits}

    assert fintech_ids, "fintech retrieval returned no samples"
    assert wellness_ids, "wellness retrieval returned no samples"
    assert fintech_ids.isdisjoint(wellness_ids), (
        f"Voice bleed: fintech and wellness retrievals share ids: {fintech_ids & wellness_ids}"
    )
    # And every fintech result is tagged fintech.
    for h in fintech_hits:
        assert h["id"].startswith("fintech"), h


def test_kb_retrieval_is_namespace_scoped(
    seeded_retrievers: tuple[VoiceRetriever, KnowledgeBaseRetriever],
    fintech_client: ClientConfig,
    wellness_client: ClientConfig,
) -> None:
    _, kb = seeded_retrievers
    fintech_chunks = kb.retrieve(fintech_client, "audit", top_k=10)
    wellness_chunks = kb.retrieve(wellness_client, "audit", top_k=10)

    assert all(c.client_id == "fintech_demo" for c in fintech_chunks)
    assert all(c.client_id == "wellness_demo" for c in wellness_chunks)

    fintech_ids = {c.source_id for c in fintech_chunks}
    wellness_ids = {c.source_id for c in wellness_chunks}
    assert fintech_ids.isdisjoint(wellness_ids)


def test_client_config_refuses_cross_client_access(
    fintech_client: ClientConfig,
    wellness_client: ClientConfig,
) -> None:
    with pytest.raises(PermissionError, match="isolation violated"):
        fintech_client.assert_isolation(wellness_client.client_id)


def test_voice_retriever_refuses_cross_client_calls(
    seeded_retrievers: tuple[VoiceRetriever, KnowledgeBaseRetriever],
    fintech_client: ClientConfig,
) -> None:
    voice, _ = seeded_retrievers
    with pytest.raises(PermissionError):
        voice.retrieve(
            fintech_client,
            "anything",
            top_k=5,
            requesting_client_id="wellness_demo",
        )


def test_consecutive_drafts_for_different_clients_do_not_bleed(
    pipeline_deps,
    fake_anthropic,
    fintech_client: ClientConfig,
    wellness_client: ClientConfig,
) -> None:
    """Edge case from CLAUDE.md §4c."""
    from src.pipeline import run_pipeline
    from tests.fixtures import sample_brief
    from tests.fixtures.fakes import make_blog_response, make_email_response

    fake_anthropic.queue(make_blog_response())
    res_a = run_pipeline(
        client=fintech_client,
        brief=sample_brief("fintech_demo", fmt="blog"),
        deps=pipeline_deps,
    )
    # Verify what was actually sent to "Claude" for client A
    fintech_call = fake_anthropic.calls[-1]
    fintech_system_text = "\n".join(b["text"] for b in fintech_call["system"])
    assert "Fed held rates" in fintech_system_text or "Rollovers are simple" in fintech_system_text, (
        "fintech voice samples did not reach the drafter"
    )
    assert "Soma 7-Day Reset" not in fintech_system_text, (
        "WELLNESS samples bled into FINTECH drafter call — P0 voice bleed"
    )

    fake_anthropic.queue(make_email_response())
    res_b = run_pipeline(
        client=wellness_client,
        brief=sample_brief("wellness_demo", fmt="email", topic="A gentle reset", keyword="reset"),
        deps=pipeline_deps,
    )
    wellness_call = fake_anthropic.calls[-1]
    wellness_system_text = "\n".join(b["text"] for b in wellness_call["system"])
    assert "Fed held rates" not in wellness_system_text, (
        "FINTECH samples bled into WELLNESS drafter call — P0 voice bleed"
    )

    assert res_a.ok and res_b.ok
