"""Blog-format convenience wrapper."""

from __future__ import annotations

from typing import Any

from src.drafter.base import ClaudeDrafter, DraftRequest
from src.drafter.schemas import BlogDraft, DraftFormat


def draft_blog(
    client_id: str,
    brief: dict[str, Any],
    voice_samples: list[dict[str, Any]],
    style_signals: dict[str, Any],
    kb_chunks: list[dict[str, Any]],
    ai_phrases: list[str],
    taboo_phrases: list[str],
    *,
    drafter: ClaudeDrafter | None = None,
    validator_feedback: str | None = None,
) -> BlogDraft:
    drafter = drafter or ClaudeDrafter()
    result = drafter.draft(
        DraftRequest(
            client_id=client_id,
            brief=brief,
            fmt=DraftFormat.BLOG,
            voice_samples=voice_samples,
            style_signals=style_signals,
            kb_chunks=kb_chunks,
            ai_phrases=ai_phrases,
            taboo_phrases=taboo_phrases,
            validator_feedback=validator_feedback,
        )
    )
    assert isinstance(result, BlogDraft)
    return result
