"""Drafter output validators."""

from src.validators.ai_detection import AIDetectionResult, validate_ai_detection
from src.validators.source import SourceValidationResult, validate_source_citations
from src.validators.voice_match import VoiceMatchResult, validate_voice_match

__all__ = [
    "AIDetectionResult",
    "SourceValidationResult",
    "VoiceMatchResult",
    "validate_ai_detection",
    "validate_source_citations",
    "validate_voice_match",
]
