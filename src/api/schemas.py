"""Brief input schema."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class BriefInput(BaseModel):
    """Submitted via the FastAPI form (or programmatic POST)."""

    client_id: str = Field(..., min_length=1, max_length=64)
    topic: str = Field(..., min_length=4, max_length=300)
    format: Literal["blog", "email", "landing"]
    keyword: str = Field(..., min_length=1, max_length=120)
    length: str = Field(..., description="Target length, e.g. '1500 words' or '3 emails'")
    audience: str = Field(..., min_length=2, max_length=300)
    cta: str = Field(default="", max_length=200)
    brief_notes: str = Field(default="", max_length=2000)

    def to_brief_dict(self) -> dict:
        return self.model_dump()
