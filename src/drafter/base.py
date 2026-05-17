"""Claude drafter wrapper.

Uses:
- claude-opus-4-7 by default (configurable via ANTHROPIC_MODEL)
- Prompt caching on system blocks for voice samples + KB (reused across re-prompts)
- Structured output via messages.parse() with Pydantic
- Typed exception handling (anthropic.RateLimitError, etc.)
- tenacity retry on transient errors only
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from src.config import get_settings
from src.drafter.prompts import build_system_blocks, build_user_message
from src.drafter.schemas import (
    BlogDraft,
    DraftFormat,
    EmailSequenceDraft,
    LandingDraft,
)
from src.logging_util import get_logger

logger = get_logger(__name__)


_FORMAT_MODELS: dict[DraftFormat, type[BaseModel]] = {
    DraftFormat.BLOG: BlogDraft,
    DraftFormat.EMAIL: EmailSequenceDraft,
    DraftFormat.LANDING: LandingDraft,
}


class DrafterError(RuntimeError):
    """Raised when the Claude call fails or its output cannot be parsed."""


@dataclass
class DraftRequest:
    """One call into the drafter. Fully self-contained for cache stability."""

    client_id: str
    brief: dict[str, Any]
    fmt: DraftFormat
    voice_samples: list[dict[str, Any]] = field(default_factory=list)
    style_signals: dict[str, Any] = field(default_factory=dict)
    kb_chunks: list[dict[str, Any]] = field(default_factory=list)
    ai_phrases: list[str] = field(default_factory=list)
    taboo_phrases: list[str] = field(default_factory=list)
    validator_feedback: str | None = None


class ClaudeDrafter:
    """Thin wrapper around anthropic.Anthropic with caching + structured outputs."""

    def __init__(
        self,
        client: Any | None = None,
        model: str | None = None,
        max_tokens: int = 16000,
    ) -> None:
        settings = get_settings()
        self.model = model or settings.anthropic_model
        self.max_tokens = max_tokens
        if client is not None:
            self._client = client
        else:
            # Defer import so tests can run without anthropic installed.
            import anthropic

            self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    def _retryable_exceptions(self) -> tuple[type[BaseException], ...]:
        try:
            import anthropic

            return (
                anthropic.APIConnectionError,
                anthropic.RateLimitError,
                anthropic.InternalServerError,
            )
        except ImportError:
            return (ConnectionError,)

    def draft(self, req: DraftRequest) -> BaseModel:
        """Produce one draft. Returns the typed Pydantic model for the format.

        Raises DrafterError on any failure. Caller (orchestrator) handles
        validator-rejection retries — this method runs Claude once.
        """
        model_cls = _FORMAT_MODELS[req.fmt]
        system_blocks = build_system_blocks(
            fmt=req.fmt,
            voice_samples=req.voice_samples,
            style_signals=req.style_signals,
            kb_chunks=req.kb_chunks,
            ai_phrases=req.ai_phrases,
            taboo_phrases=req.taboo_phrases,
        )
        user_message = build_user_message(req.brief, req.validator_feedback)

        logger.info(
            "drafter.call",
            extra={
                "client_id": req.client_id,
                "event": "drafter.call",
                "iteration": 0 if req.validator_feedback is None else 1,
            },
        )

        return self._call_with_retry(model_cls, system_blocks, user_message, req.client_id)

    def _call_with_retry(
        self,
        model_cls: type[BaseModel],
        system_blocks: list[dict[str, Any]],
        user_message: str,
        client_id: str,
    ) -> BaseModel:
        @retry(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=2, max=20),
            retry=retry_if_exception_type(self._retryable_exceptions()),
            reraise=True,
        )
        def _do_call() -> BaseModel:
            try:
                response = self._client.messages.parse(
                    model=self.model,
                    max_tokens=self.max_tokens,
                    system=system_blocks,
                    messages=[{"role": "user", "content": user_message}],
                    output_format=model_cls,
                )
            except Exception as exc:
                # Re-raise typed anthropic errors so tenacity can decide; wrap others.
                if exc.__class__.__module__.startswith("anthropic"):
                    raise
                raise DrafterError(f"Claude call failed: {exc!r}") from exc

            self._log_cache_usage(response, client_id)
            parsed = getattr(response, "parsed_output", None)
            if parsed is None:
                raise DrafterError(
                    "Claude returned no parsed_output (likely refusal or schema mismatch). "
                    f"stop_reason={getattr(response, 'stop_reason', None)}"
                )
            if not isinstance(parsed, model_cls):
                raise DrafterError(
                    f"parsed_output is {type(parsed).__name__}, expected {model_cls.__name__}"
                )
            return parsed

        try:
            return _do_call()
        except DrafterError:
            raise
        except Exception as exc:
            # tenacity reraises the last attempt's exception verbatim.
            raise DrafterError(f"Claude call exhausted retries: {exc!r}") from exc

    @staticmethod
    def _log_cache_usage(response: Any, client_id: str) -> None:
        usage = getattr(response, "usage", None)
        if usage is None:
            return
        logger.info(
            "drafter.usage",
            extra={
                "client_id": client_id,
                "event": "drafter.usage",
                "rule": (
                    f"input={getattr(usage, 'input_tokens', 0)}"
                    f" cache_read={getattr(usage, 'cache_read_input_tokens', 0)}"
                    f" cache_write={getattr(usage, 'cache_creation_input_tokens', 0)}"
                    f" output={getattr(usage, 'output_tokens', 0)}"
                ),
            },
        )
