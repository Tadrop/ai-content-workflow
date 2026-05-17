"""Prompt assembly for the drafter.

Caching design (see shared/prompt-caching.md):
- tools render at position 0 (deterministic).
- system blocks render next. We split system into:
    [0] frozen instruction prelude  -> cache (stable across all clients)
    [1] format scaffold              -> cache (stable per format)
    [2] voice samples + style sigs   -> cache (stable per client, large, hot path)
    [3] KB chunks for this brief     -> cache (stable across re-prompts of THIS brief)
- The brief + any validator-feedback go in the user message, AFTER the last
  breakpoint, so re-prompts only invalidate the user turn.

Banner text is NEVER inlined into the drafter prompt — the assembler adds it
to the final Google Doc. The drafter does not know about the banner.
"""

from __future__ import annotations

from typing import Any

from src.drafter.schemas import DraftFormat

_INSTRUCTION_PRELUDE = """You are a senior brand copywriter producing first-draft content for in-house editors at Northstar Marketing. \
Your job is to skip the blank-page stage — produce a strong, on-voice first draft that editors will refine.

Hard rules — these are non-negotiable:
1. Match the supplied client voice exactly. Sentence-length distribution, cadence, vocabulary richness, and \
typical openings/closings must mirror the voice samples. Do not impose a generic editorial voice.
2. Never invent statistics, dates, prices, percentages, named individuals, or direct quotes. \
Every numeric or quoted claim in the body MUST come from the supplied knowledge-base chunks and MUST be cited in facts_used[].
3. If the brief asks for a stat the knowledge base does not contain, omit the stat — rewrite the sentence so it stands without one.
4. Avoid AI-tell phrases that pattern-match generic LLM output. Match human cadence in the voice samples.
5. Avoid any taboo phrases the client config flags.
6. Return only the structured output specified — no preamble, no explanation, no markdown fences around the JSON."""


_FORMAT_SCAFFOLDS: dict[DraftFormat, str] = {
    DraftFormat.BLOG: """FORMAT: blog post
Target length: 1000-2500 words (use the requested length from the brief; ±10%).
Structure: H1, lede that earns the click, 4-7 H2 sections with concrete subpoints, a closing that is not titled "Conclusion".
SEO: H1 contains the target keyword naturally; meta_description is 140-160 chars, includes the keyword, reads as a sentence a human would write.
Internal links: suggest 2-5 specific topics this should link to (anchor + topic + why).
Tone: match the voice samples. Do not switch to a generic blog voice.""",
    DraftFormat.EMAIL: """FORMAT: email sequence (3-5 emails)
Each email: subject (4-12 words), preview text (one short sentence), body (90-220 words), single CTA.
First email earns attention; middle emails deliver concrete value tied to the audience; last email closes with a clean ask.
Subjects should not all open the same way — vary cadence as the voice samples do.""",
    DraftFormat.LANDING: """FORMAT: landing page copy
Sections: H1, hero subhead, value-prop block (3-5 bullets in prose), social-proof framing (without inventing any quote/stat), \
objection handler, primary CTA, optional secondary CTA.
H1: clear value statement, contains the target keyword if it fits the voice. Subhead extends the H1, does not repeat it.
Hold the voice all the way through — landing copy should not slip into generic "we help you X" cadence.""",
}


def _voice_sample_block(voice_samples: list[dict[str, Any]], style_signals: dict[str, Any]) -> str:
    if not voice_samples:
        return "(No voice samples supplied — fall back to a generic, brand-safe editorial tone, and flag voice_match_self_assessment as low-confidence.)"
    lines = ["VOICE SAMPLES — match the rhythm, sentence length distribution, and vocabulary of these pieces:"]
    for i, sample in enumerate(voice_samples, 1):
        title = sample.get("title", f"Sample {i}")
        text = sample.get("text", "")
        lines.append(f"\n--- Sample {i}: {title} ---\n{text}")
    lines.append("\nSTYLE SIGNALS (from the samples above):")
    for k, v in style_signals.items():
        lines.append(f"- {k}: {v}")
    return "\n".join(lines)


def _kb_block(kb_chunks: list[dict[str, Any]]) -> str:
    if not kb_chunks:
        return "KNOWLEDGE BASE: (no facts retrieved — do not include any numeric stat, named individual, or quoted line in this draft)."
    lines = ["KNOWLEDGE BASE — the ONLY facts you may cite. Cite each by source_id in facts_used[]:"]
    for chunk in kb_chunks:
        sid = chunk.get("source_id") or chunk.get("id", "")
        text = chunk.get("text", "")
        lines.append(f"\n[source_id: {sid}]\n{text}")
    return "\n".join(lines)


def _avoid_list_block(ai_phrases: list[str], taboo_phrases: list[str]) -> str:
    parts = []
    if ai_phrases:
        parts.append("AI-tell phrases to avoid completely:\n" + "\n".join(f"- {p}" for p in ai_phrases))
    if taboo_phrases:
        parts.append("\nClient-specific taboo phrases (NEVER use these):\n" + "\n".join(f"- {p}" for p in taboo_phrases))
    return "\n".join(parts) if parts else ""


def build_system_blocks(
    fmt: DraftFormat,
    voice_samples: list[dict[str, Any]],
    style_signals: dict[str, Any],
    kb_chunks: list[dict[str, Any]],
    ai_phrases: list[str],
    taboo_phrases: list[str],
) -> list[dict[str, Any]]:
    """Return system blocks ordered stable-first, with cache_control on cacheable boundaries.

    Order matters — prompt caching is a prefix match.
    """
    blocks: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": _INSTRUCTION_PRELUDE,
            # Stable across every request -> cache.
            "cache_control": {"type": "ephemeral"},
        },
        {
            "type": "text",
            "text": _FORMAT_SCAFFOLDS[fmt],
            # Stable per format -> cache.
            "cache_control": {"type": "ephemeral"},
        },
        {
            "type": "text",
            "text": _voice_sample_block(voice_samples, style_signals),
            # Stable per client, large, reused across re-prompts -> cache. CRITICAL.
            "cache_control": {"type": "ephemeral"},
        },
        {
            "type": "text",
            "text": _kb_block(kb_chunks),
            # Stable across re-prompts of THIS brief (KB doesn't change mid-loop) -> cache.
            "cache_control": {"type": "ephemeral"},
        },
    ]
    avoid_text = _avoid_list_block(ai_phrases, taboo_phrases)
    if avoid_text:
        # No cache_control here — keeps us under the 4-breakpoint cap.
        blocks.append({"type": "text", "text": avoid_text})
    return blocks


def build_user_message(brief: dict[str, Any], validator_feedback: str | None = None) -> str:
    """The volatile turn. Changes per re-prompt, so kept AFTER the last cache breakpoint."""
    lines = [
        "BRIEF:",
        f"- Topic: {brief.get('topic', '')}",
        f"- Target keyword: {brief.get('keyword', '')}",
        f"- Target length: {brief.get('length', '')}",
        f"- Audience: {brief.get('audience', '')}",
        f"- CTA: {brief.get('cta', '')}",
    ]
    notes = brief.get("brief_notes", "") or ""
    if notes:
        lines.append(f"- Notes: {notes}")
    if validator_feedback:
        lines += [
            "",
            "PRIOR DRAFT WAS REJECTED. Address every item below in this revision:",
            validator_feedback,
        ]
    lines += ["", "Return the structured output. No preamble."]
    return "\n".join(lines)
