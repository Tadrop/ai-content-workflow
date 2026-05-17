"""Drafter wrapper tests.

Verify:
- Correct model id is passed.
- Voice samples + KB are placed in system blocks with cache_control.
- Banner text is NEVER in the prompt sent to Claude.
- Validator feedback lands in the USER turn on re-prompt (so cache stays warm).
"""

from __future__ import annotations

from src.constants import AI_FIRSTDRAFT_BANNER
from src.drafter import ClaudeDrafter, DraftFormat, DraftRequest
from tests.fixtures import sample_brief
from tests.fixtures.fakes import FakeAnthropicClient, make_blog_response


def _voice_samples() -> list[dict]:
    return [
        {"id": "s1", "title": "S1", "text": "Short. Punchy. Like this."},
        {"id": "s2", "title": "S2", "text": "Another short one. With two sentences."},
    ]


def _kb_chunks() -> list[dict]:
    return [{"source_id": "kb-1", "text": "The audit rate was 0.38% in 2024.", "citation": "IRS Data Book"}]


def test_drafter_uses_configured_model() -> None:
    fake = FakeAnthropicClient([make_blog_response()])
    drafter = ClaudeDrafter(client=fake, model="claude-opus-4-7", max_tokens=4096)
    drafter.draft(
        DraftRequest(
            client_id="fintech_demo",
            brief=sample_brief("fintech_demo"),
            fmt=DraftFormat.BLOG,
            voice_samples=_voice_samples(),
            style_signals={"mean_sentence_length_words": "7.0"},
            kb_chunks=_kb_chunks(),
            ai_phrases=["delve into"],
            taboo_phrases=[],
        )
    )
    assert fake.calls, "drafter did not call Claude"
    assert fake.calls[0]["model"] == "claude-opus-4-7"


def test_voice_samples_and_kb_have_cache_control() -> None:
    fake = FakeAnthropicClient([make_blog_response()])
    drafter = ClaudeDrafter(client=fake, model="claude-opus-4-7")
    drafter.draft(
        DraftRequest(
            client_id="fintech_demo",
            brief=sample_brief("fintech_demo"),
            fmt=DraftFormat.BLOG,
            voice_samples=_voice_samples(),
            style_signals={},
            kb_chunks=_kb_chunks(),
            ai_phrases=[],
            taboo_phrases=[],
        )
    )
    system_blocks = fake.calls[0]["system"]
    cached = [b for b in system_blocks if "cache_control" in b]
    # Prelude, format scaffold, voice, KB — all should be cached.
    assert len(cached) >= 4, [b["text"][:40] for b in system_blocks]

    voice_block = next(b for b in system_blocks if "VOICE SAMPLES" in b["text"])
    kb_block = next(b for b in system_blocks if "KNOWLEDGE BASE" in b["text"])
    assert voice_block["cache_control"] == {"type": "ephemeral"}
    assert kb_block["cache_control"] == {"type": "ephemeral"}


def test_banner_text_never_in_prompt() -> None:
    """P0: the assembler owns the banner. The drafter never sees it."""
    fake = FakeAnthropicClient([make_blog_response()])
    drafter = ClaudeDrafter(client=fake, model="claude-opus-4-7")
    drafter.draft(
        DraftRequest(
            client_id="fintech_demo",
            brief=sample_brief("fintech_demo"),
            fmt=DraftFormat.BLOG,
            voice_samples=_voice_samples(),
            style_signals={},
            kb_chunks=_kb_chunks(),
            ai_phrases=[],
            taboo_phrases=[],
        )
    )
    call = fake.calls[0]
    all_text = "".join(b["text"] for b in call["system"]) + str(call["messages"])
    assert AI_FIRSTDRAFT_BANNER not in all_text


def test_validator_feedback_goes_into_user_turn() -> None:
    """The feedback must land AFTER the last cache breakpoint, so re-prompts stay warm."""
    fake = FakeAnthropicClient([make_blog_response()])
    drafter = ClaudeDrafter(client=fake, model="claude-opus-4-7")
    feedback = "REJECTED: rewrite without the 73% stat"
    drafter.draft(
        DraftRequest(
            client_id="fintech_demo",
            brief=sample_brief("fintech_demo"),
            fmt=DraftFormat.BLOG,
            voice_samples=_voice_samples(),
            style_signals={},
            kb_chunks=_kb_chunks(),
            ai_phrases=[],
            taboo_phrases=[],
            validator_feedback=feedback,
        )
    )
    call = fake.calls[0]
    user_message = call["messages"][0]["content"]
    assert feedback in user_message
    # Confirm it's NOT in any system block.
    for b in call["system"]:
        assert feedback not in b["text"]
