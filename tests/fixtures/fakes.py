"""Fakes that stand in for real APIs.

FakeAnthropicClient mimics the surface used by ClaudeDrafter:
- client.messages.parse(...) returning an object with .parsed_output + .usage.

A FakeDraftBuilder produces a deterministic BlogDraft (or EmailSequenceDraft /
LandingDraft) on demand, so tests can script "first attempt fails source
validator, second attempt passes" scenarios.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from src.drafter.schemas import (
    BlogDraft,
    EmailDraft,
    EmailSequenceDraft,
    FactReference,
    LandingDraft,
    LinkSuggestion,
)


@dataclass
class _Usage:
    input_tokens: int = 100
    output_tokens: int = 800
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0


@dataclass
class _ParsedResponse:
    parsed_output: BaseModel
    stop_reason: str = "end_turn"
    usage: _Usage = field(default_factory=_Usage)


class _MessagesAPI:
    def __init__(self, parent: FakeAnthropicClient) -> None:
        self._parent = parent

    def parse(self, **kwargs: Any) -> _ParsedResponse:
        return self._parent._next_response(**kwargs)


class FakeAnthropicClient:
    """Drop-in fake for `anthropic.Anthropic()` covering only the parse() path."""

    def __init__(self, responses: list[BaseModel] | None = None) -> None:
        self._queue: list[BaseModel] = list(responses or [])
        self.calls: list[dict[str, Any]] = []
        self.messages = _MessagesAPI(self)

    def queue(self, *responses: BaseModel) -> None:
        self._queue.extend(responses)

    def _next_response(self, **kwargs: Any) -> _ParsedResponse:
        self.calls.append(kwargs)
        if not self._queue:
            raise RuntimeError(
                "FakeAnthropicClient: response queue empty. "
                "Test scripted fewer drafts than the pipeline requested."
            )
        nxt = self._queue.pop(0)
        # Simulate progressively warmer cache on subsequent calls.
        usage = _Usage(
            cache_read_input_tokens=5000 if len(self.calls) > 1 else 0,
            cache_creation_input_tokens=5000 if len(self.calls) == 1 else 0,
        )
        return _ParsedResponse(parsed_output=nxt, usage=usage)


# -------- canned draft builders --------


def _passing_blog_body(stat_phrase: str = "0.38%") -> str:
    """Body matched to the synthetic fintech voice: short, declarative sentences."""
    return (
        "Audits feel scarier than they are.\n\n"
        "Most owners never see one. The rate is small. "
        f"The IRS audit rate was {stat_phrase} in 2024. "
        "What matters is how you respond.\n\n"
        "## What records to keep\n\n"
        "Keep the basics. Receipts. Mileage logs. "
        "Contractor 1099s. Apex Financial recommends seven years of records.\n\n"
        "## Three things to fix this quarter\n\n"
        "First, stop using round numbers. They draw attention. "
        "Second, document the home office. A photo is enough. "
        "Third, classify contractors correctly. The penalty stings.\n\n"
        "## What to do if a letter arrives\n\n"
        "Read it twice. Call your accountant. "
        "Most letters resolve with one response. Preparation is the whole game."
    )


def make_blog_response(
    *,
    include_unsourced_stat: bool = False,
    include_ai_phrase: bool = False,
    long_sentences_only: bool = False,
    add_orphan_citation: bool = False,
) -> BlogDraft:
    """Build a BlogDraft useful for the test matrix.

    Flags simulate the three validator-failure modes (source, ai-detection, voice-match).
    """
    body = _passing_blog_body()
    if include_unsourced_stat:
        body = body.replace("seventy-five basis points", "seventy-five basis points")
        body += "\n\nIndustry research shows 73% of audits begin with a mismatch notice."
    if include_ai_phrase:
        body += (
            "\n\nIn today's fast-paced world, business owners must navigate the complexities of compliance. "
            "It is worth noting that preparation is paramount."
        )
    if long_sentences_only:
        # Replace whole body with a single long-sentence paragraph that diverges
        # heavily from the fintech voice (short, declarative sample profile).
        body = (
            "Audit preparation is one of those quietly important workstreams that small business owners "
            "often discover too late, after a notice has already arrived in the mail, which is precisely "
            "the moment when a thoughtful, well-organized approach to record-keeping pays the largest "
            "dividends and tends to feel, in retrospect, like the cheapest insurance policy a founder "
            "could have purchased for the long-term health of their company, even though it required "
            "very little effort to put in place at the very beginning when the company was still small "
            "and the records were still simple enough to manage without dedicated systems or staff. "
            "When founders take audit preparation seriously from the start, they save themselves the "
            "compounding cost of reconstructing records later under the pressure of a real deadline, "
            "and they discover along the way that good record-keeping habits flow into every other "
            "part of running a tighter, more legible, more investable business over the years that follow."
        )

    facts = [
        FactReference(
            claim="The IRS reported an audit rate of 0.38% for small businesses in 2024.",
            source_id="fintech-kb-audit-rate-2024",
            source_excerpt="IRS small-business audit rate in fiscal year 2024 was 0.38%",
        ),
        FactReference(
            claim="Apex Financial recommends retaining records for seven years.",
            source_id="fintech-kb-records-7yr",
            source_excerpt="retaining business tax records for seven years",
        ),
    ]
    if add_orphan_citation:
        facts.append(
            FactReference(
                claim="A made-up fact",
                source_id="this-source-does-not-exist",
                source_excerpt="nope",
            )
        )

    return BlogDraft(
        h1="How small businesses can prepare for an audit",
        meta_description="A practical guide to audit preparation for small businesses, focused on what to do before any letter arrives.",
        internal_link_suggestions=[
            LinkSuggestion(
                anchor_text="our SMB tax report",
                target_topic="Apex Financial 2024 SMB tax report",
                rationale="Cited stat lives here",
            )
        ],
        facts_used=facts,
        voice_match_self_assessment="Short, declarative sentences. Matches the fintech sample cadence.",
        body=body,
        estimated_word_count=max(600, len(body.split())),
    )


def make_email_response() -> EmailSequenceDraft:
    return EmailSequenceDraft(
        sequence_name="Soma 7-Day Reset onboarding",
        emails=[
            EmailDraft(
                subject="Day 1: One small habit",
                preview_text="You do not have to overhaul your life, just one thing today.",
                body=(
                    "Welcome in. The Soma 7-Day Reset starts with one small thing, "
                    "and today that thing is a consistent sleep window. "
                    "Pick a bedtime you can keep for seven nights. That is the whole assignment."
                ),
                cta="Start your free 7-day reset",
            ),
            EmailDraft(
                subject="Day 2: Drink the glass",
                preview_text="Hydration before caffeine, just for today.",
                body=(
                    "If yesterday felt small, good. It was supposed to. "
                    "Today: one glass of water before your first coffee. That is it. "
                    "Small habits compound when they are easy to keep."
                ),
                cta="Start your free 7-day reset",
            ),
            EmailDraft(
                subject="Day 3: Ten minutes outside",
                preview_text="Morning light is the cheapest mood lift you can buy.",
                body=(
                    "Ten minutes outside in the morning resets the body's internal clock. "
                    "Walk around the block, water a plant on the porch, anything that puts daylight on your face. "
                    "If the weather is bad, sit by a window. The point is the rhythm, not perfection."
                ),
                cta="Start your free 7-day reset",
            ),
        ],
        internal_link_suggestions=[],
        facts_used=[
            FactReference(
                claim="Soma 7-Day Reset introduces one small habit per day.",
                source_id="wellness-kb-7day-reset",
                source_excerpt="introduces a single small habit each day",
            )
        ],
        voice_match_self_assessment="Warm, second person, varied sentence lengths.",
    )


def make_landing_response() -> LandingDraft:
    return LandingDraft(
        h1="Audit preparation, before any letter arrives",
        hero_subhead="A short walkthrough of the three records every small business should keep tight this quarter.",
        meta_description="Practical audit preparation guidance for small businesses, focused on what to do before any letter arrives.",
        body=(
            "Most audits never happen. The ones that do are easier when your records are tidy. "
            "Apex Financial helps small business owners build the habits that turn an audit notice into a one-day task. "
            "Records. Mileage. Contractor classification. The basics, done correctly, every quarter."
        ),
        primary_cta="Book a free 30-minute consultation",
        secondary_cta="Read the 2024 SMB tax report",
        internal_link_suggestions=[],
        facts_used=[
            FactReference(
                claim="Apex Financial recommends seven-year retention.",
                source_id="fintech-kb-records-7yr",
                source_excerpt="retaining business tax records for seven years",
            )
        ],
        voice_match_self_assessment="Short and declarative, on-voice for the fintech sample.",
    )


# Re-exported so tests can `from tests.fixtures.fakes import FakeDraftBuilder`
class FakeDraftBuilder:
    """Convenience namespace for callers who prefer object-style imports."""

    blog = staticmethod(make_blog_response)
    email = staticmethod(make_email_response)
    landing = staticmethod(make_landing_response)
