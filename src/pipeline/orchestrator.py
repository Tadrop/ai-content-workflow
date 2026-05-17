"""End-to-end pipeline.

This is where the self-annealing validator loop lives:
  draft -> validate -> reject? -> re-prompt drafter with feedback -> ...
Capped at DEFAULT_MAX_REDRAFT_ATTEMPTS.

Re-prompts reuse the same system blocks (voice samples + KB are cached) and
only change the user turn. That's the whole point of the caching design.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from src.assembler import AssembledDoc, LocalFileAssembler
from src.config import ClientConfig, load_ai_phrases
from src.constants import (
    DEFAULT_MAX_REDRAFT_ATTEMPTS,
    VOICE_SAMPLE_MIN_FOR_PROFILE,
)
from src.drafter import ClaudeDrafter, DrafterError, DraftFormat, DraftRequest
from src.kb import KBChunk, KnowledgeBaseRetriever
from src.logging_util import brief_hash, get_logger
from src.plagiarism import PlagiarismCheck, StubPlagiarismClient
from src.validators import (
    AIDetectionResult,
    SourceValidationResult,
    VoiceMatchResult,
    validate_ai_detection,
    validate_source_citations,
    validate_voice_match,
)
from src.voice import VoiceRetriever, extract_style_signals

logger = get_logger(__name__)


@dataclass
class PipelineDeps:
    """Injected collaborators — lets tests swap any of them out."""

    drafter: ClaudeDrafter
    voice: VoiceRetriever
    kb: KnowledgeBaseRetriever
    plagiarism: Any  # _PlagiarismClient protocol; StubPlagiarismClient by default
    assembler: Any  # LocalFileAssembler | GoogleDocsAssembler

    @classmethod
    def default(cls) -> PipelineDeps:
        return cls(
            drafter=ClaudeDrafter(),
            voice=VoiceRetriever(),
            kb=KnowledgeBaseRetriever(),
            plagiarism=StubPlagiarismClient(),
            assembler=LocalFileAssembler(),
        )


@dataclass
class PipelineResult:
    ok: bool
    draft: BaseModel | None
    assembled: AssembledDoc | None
    iterations: int
    validator_history: list[dict[str, Any]] = field(default_factory=list)
    plagiarism: PlagiarismCheck | None = None
    flagged_reason: str | None = None
    low_confidence: bool = False


def _format_for(fmt: str) -> DraftFormat:
    try:
        return DraftFormat(fmt)
    except ValueError as exc:
        raise ValueError(f"Unsupported format: {fmt!r}. Use blog | email | landing.") from exc


def _build_validator_feedback(
    src: SourceValidationResult,
    ai: AIDetectionResult,
    voice: VoiceMatchResult,
) -> str:
    pieces = [r.to_feedback() for r in (src, ai, voice) if not r.ok]
    return "\n\n".join(p for p in pieces if p)


def run_pipeline(
    *,
    client: ClientConfig,
    brief: dict[str, Any],
    deps: PipelineDeps | None = None,
    max_iterations: int = DEFAULT_MAX_REDRAFT_ATTEMPTS,
) -> PipelineResult:
    """Run the full pipeline for one brief.

    Steps: retrieve voice + KB -> draft -> validate (loop) -> plagiarism -> assemble.
    Returns a PipelineResult. Does NOT raise on validator/plagiarism failure
    — those are reported in the result and the caller decides what to do
    (e.g. show writer a flagged page instead of a Google Doc).
    """
    deps = deps or PipelineDeps.default()
    bhash = brief_hash(brief)
    log_extra = {"client_id": client.client_id, "brief_hash": bhash}

    fmt = _format_for(brief["format"])
    query_text = f"{brief.get('topic', '')} {brief.get('keyword', '')}".strip()

    # --- retrieve voice samples ---
    voice_hits = deps.voice.retrieve(client, query_text, top_k=5)
    voice_texts = [v["text"] for v in voice_hits]
    style_signals = extract_style_signals(voice_texts).to_prompt_dict()
    low_confidence = len(voice_hits) < VOICE_SAMPLE_MIN_FOR_PROFILE

    # --- retrieve KB facts ---
    kb_chunks: list[KBChunk] = deps.kb.retrieve(client, query_text, top_k=5)
    kb_dicts = [c.to_drafter_dict() for c in kb_chunks]

    ai_phrases = load_ai_phrases()
    history: list[dict[str, Any]] = []
    validator_feedback: str | None = None
    draft: BaseModel | None = None

    for i in range(max_iterations):
        logger.info(
            "pipeline.iteration",
            extra={**log_extra, "event": "pipeline.iteration", "iteration": i},
        )

        try:
            draft = deps.drafter.draft(
                DraftRequest(
                    client_id=client.client_id,
                    brief=brief,
                    fmt=fmt,
                    voice_samples=voice_hits,
                    style_signals=style_signals,
                    kb_chunks=kb_dicts,
                    ai_phrases=ai_phrases,
                    taboo_phrases=client.taboo_phrases,
                    validator_feedback=validator_feedback,
                )
            )
        except DrafterError as exc:
            logger.error(
                "pipeline.draft_failed",
                extra={**log_extra, "event": "pipeline.draft_failed", "rule": str(exc)},
            )
            return PipelineResult(
                ok=False,
                draft=None,
                assembled=None,
                iterations=i + 1,
                validator_history=history,
                flagged_reason=f"Drafter failed: {exc}",
                low_confidence=low_confidence,
            )

        body_text = _body_for_validation(draft)
        facts_used = getattr(draft, "facts_used", [])

        src_res = validate_source_citations(body_text, facts_used, kb_chunks)
        ai_res = validate_ai_detection(
            body_text,
            ai_phrases=ai_phrases,
            taboo_phrases=client.taboo_phrases,
            threshold=client.ai_phrase_threshold,
        )
        # Cold-start: when fewer than VOICE_SAMPLE_MIN_FOR_PROFILE samples are
        # available, voice-match fails open and we lean on the low-confidence
        # banner. Source-citation + AI-detection stay enforced — those are P0.
        voice_res = validate_voice_match(
            body_text,
            voice_samples=[] if low_confidence else voice_texts,
            threshold=client.kl_divergence_threshold,
        )

        history.append(
            {
                "iteration": i,
                "source_ok": src_res.ok,
                "ai_ok": ai_res.ok,
                "voice_ok": voice_res.ok,
                "kl_divergence": voice_res.kl_divergence,
                "ai_hits": ai_res.total_hits,
            }
        )

        if src_res.ok and ai_res.ok and voice_res.ok:
            break

        validator_feedback = _build_validator_feedback(src_res, ai_res, voice_res)
        logger.info(
            "pipeline.validator_reject",
            extra={
                **log_extra,
                "event": "pipeline.validator_reject",
                "iteration": i,
                "rule": f"source={src_res.ok} ai={ai_res.ok} voice={voice_res.ok}",
            },
        )
    else:
        # Exhausted retries.
        return PipelineResult(
            ok=False,
            draft=draft,
            assembled=None,
            iterations=max_iterations,
            validator_history=history,
            flagged_reason=(
                f"Validators rejected the draft after {max_iterations} attempts. "
                "Route to a human writer to start from scratch."
            ),
            low_confidence=low_confidence,
        )

    assert draft is not None  # for type checker

    # --- plagiarism check ---
    plag = deps.plagiarism.check(
        _body_for_validation(draft),
        threshold_percent=client.plagiarism_match_threshold,
    )
    if not plag.clean:
        logger.warning(
            "pipeline.plagiarism_flagged",
            extra={
                **log_extra,
                "event": "pipeline.plagiarism_flagged",
                "rule": f"matches={len(plag.matches)} threshold={plag.threshold_percent}",
            },
        )
        return PipelineResult(
            ok=False,
            draft=draft,
            assembled=None,
            iterations=len(history),
            validator_history=history,
            plagiarism=plag,
            flagged_reason=plag.to_feedback(),
            low_confidence=low_confidence,
        )

    # --- assemble ---
    title = brief.get("topic", "Untitled brief")[:80]
    assembled = deps.assembler.assemble(
        client_id=client.client_id,
        title=title,
        draft=draft,
        low_confidence=low_confidence,
    )

    return PipelineResult(
        ok=True,
        draft=draft,
        assembled=assembled,
        iterations=len(history),
        validator_history=history,
        plagiarism=plag,
        low_confidence=low_confidence,
    )


def _body_for_validation(draft: BaseModel) -> str:
    """Return the text validators should operate on."""
    body = getattr(draft, "body", None)
    if isinstance(body, str):
        return body
    # EmailSequenceDraft body is computed via @property
    return str(body) if body is not None else ""
