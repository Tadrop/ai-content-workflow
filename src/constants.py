"""Banner constants and named magic strings. Never inline these in prompts."""

from typing import Final

AI_FIRSTDRAFT_BANNER: Final[str] = "AI FIRST-DRAFT — INTERNAL REVIEW ONLY"

LOW_CONFIDENCE_BANNER: Final[str] = (
    "LOW-CONFIDENCE VOICE MATCH — fewer than 5 voice samples available"
)

VOICE_SAMPLE_MIN_FOR_PROFILE: Final[int] = 5

DEFAULT_MAX_REDRAFT_ATTEMPTS: Final[int] = 3
