"""AI-detection-phrase validator tests.

CLAUDE.md required: "AI-detection phrase count above threshold is rejected".
"""

from __future__ import annotations

from src.validators import validate_ai_detection
from tests.fixtures.fakes import make_blog_response


def test_clean_draft_passes_ai_detection(ai_phrases: list[str]) -> None:
    draft = make_blog_response()
    res = validate_ai_detection(draft.body, ai_phrases=ai_phrases, taboo_phrases=[], threshold=2)
    assert res.ok, res.to_feedback()
    assert res.total_hits == 0


def test_ai_phrase_count_above_threshold_is_rejected(ai_phrases: list[str]) -> None:
    """REQUIRED by CLAUDE.md §9."""
    draft = make_blog_response(include_ai_phrase=True)
    res = validate_ai_detection(draft.body, ai_phrases=ai_phrases, taboo_phrases=[], threshold=2)
    assert not res.ok
    assert res.total_hits >= 2
    feedback = res.to_feedback()
    assert "AI-tell" in feedback


def test_taboo_phrase_is_rejected_regardless_of_threshold(ai_phrases: list[str]) -> None:
    body = "This is a perfectly normal sentence about guaranteed returns. That is the only red flag."
    res = validate_ai_detection(body, ai_phrases=ai_phrases, taboo_phrases=["guaranteed returns"], threshold=99)
    assert not res.ok
    assert "guaranteed returns" in res.taboo_hits
