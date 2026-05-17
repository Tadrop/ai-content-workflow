"""Pydantic schemas for drafter outputs.

Every numeric fact, statistic, or quoted line must reference an entry in
facts_used[], and every entry must trace to a retrieved KB chunk.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator


class DraftFormat(str, Enum):
    BLOG = "blog"
    EMAIL = "email"
    LANDING = "landing"


class FactReference(BaseModel):
    """One factual claim, with source. Validated against KB at validation time."""

    claim: str = Field(..., min_length=1, description="The factual claim as it appears in the body.")
    source_id: str = Field(..., min_length=1, description="KB chunk id this claim traces to.")
    source_excerpt: str = Field(..., min_length=1, description="Verbatim KB excerpt supporting the claim.")


class LinkSuggestion(BaseModel):
    anchor_text: str = Field(..., min_length=1)
    target_topic: str = Field(..., min_length=1, description="Topic / page this should link to.")
    rationale: str = Field(default="", description="Why this link strengthens the piece.")


class _DraftBase(BaseModel):
    """Shared scaffolding for every format."""

    h1: str = Field(..., min_length=3, max_length=200)
    meta_description: str = Field(..., min_length=20, max_length=180)
    internal_link_suggestions: list[LinkSuggestion] = Field(default_factory=list)
    facts_used: list[FactReference] = Field(default_factory=list)
    voice_match_self_assessment: str = Field(default="", max_length=600)

    @field_validator("meta_description")
    @classmethod
    def _strip_meta(cls, v: str) -> str:
        return v.strip()


class BlogDraft(_DraftBase):
    body: str = Field(..., min_length=600, description="Blog body in markdown.")
    estimated_word_count: int = Field(..., ge=600)


class EmailDraft(BaseModel):
    subject: str = Field(..., min_length=4, max_length=120)
    preview_text: str = Field(..., min_length=4, max_length=140)
    body: str = Field(..., min_length=60)
    cta: str = Field(..., min_length=2, max_length=120)


class EmailSequenceDraft(BaseModel):
    sequence_name: str = Field(..., min_length=3)
    emails: list[EmailDraft] = Field(..., min_length=3, max_length=5)
    internal_link_suggestions: list[LinkSuggestion] = Field(default_factory=list)
    facts_used: list[FactReference] = Field(default_factory=list)
    voice_match_self_assessment: str = Field(default="", max_length=600)

    # Mirror _DraftBase shape for uniform handling downstream.
    @property
    def h1(self) -> str:
        return self.sequence_name

    @property
    def meta_description(self) -> str:
        return self.emails[0].preview_text if self.emails else ""

    @property
    def body(self) -> str:
        parts: list[str] = []
        for i, e in enumerate(self.emails, 1):
            parts.append(f"### Email {i}: {e.subject}\n\n_Preview:_ {e.preview_text}\n\n{e.body}\n\n**CTA:** {e.cta}")
        return "\n\n---\n\n".join(parts)


class LandingDraft(_DraftBase):
    hero_subhead: str = Field(..., min_length=10, max_length=300)
    body: str = Field(..., min_length=200, description="Landing copy: value props, social proof, CTA framing.")
    primary_cta: str = Field(..., min_length=2, max_length=80)
    secondary_cta: str = Field(default="", max_length=80)
