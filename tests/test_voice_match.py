"""Voice-match validator (KL divergence on sentence-length distribution)."""

from __future__ import annotations

from src.validators import validate_voice_match
from tests.fixtures import fintech_voice_samples
from tests.fixtures.fakes import make_blog_response


def test_clean_draft_matches_voice() -> None:
    samples = [s["text"] for s in fintech_voice_samples()]
    draft = make_blog_response()
    res = validate_voice_match(draft.body, voice_samples=samples, threshold=0.5)
    assert res.ok, res.to_feedback()


def test_long_sentence_only_draft_diverges_from_short_sentence_voice() -> None:
    samples = [s["text"] for s in fintech_voice_samples()]
    draft = make_blog_response(long_sentences_only=True)
    # Fintech samples are short + declarative; a long-sentence draft should diverge.
    res = validate_voice_match(draft.body, voice_samples=samples, threshold=0.35)
    assert not res.ok
    assert res.kl_divergence > res.threshold


def test_voice_match_skips_gracefully_without_samples() -> None:
    """Cold-start case: no voice samples available."""
    draft = make_blog_response()
    res = validate_voice_match(draft.body, voice_samples=[], threshold=0.35)
    assert res.ok  # Fail-open; pipeline flags as low_confidence separately.
    assert res.sample_size == 0
