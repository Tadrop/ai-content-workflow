"""Voice-match validator: KL divergence on sentence-length distribution.

Build a length-bucket distribution for the draft and for the voice samples,
then compute KL(draft || samples). If above threshold, reject.

Buckets: 1-5, 6-10, 11-15, 16-20, 21-25, 26-30, 31+ words.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from src.voice.profile import sentence_lengths

_BUCKETS = [(1, 5), (6, 10), (11, 15), (16, 20), (21, 25), (26, 30), (31, 10_000)]


def _bucketize(lengths: list[int]) -> list[float]:
    if not lengths:
        return [0.0] * len(_BUCKETS)
    counts = [0] * len(_BUCKETS)
    for length in lengths:
        for i, (lo, hi) in enumerate(_BUCKETS):
            if lo <= length <= hi:
                counts[i] += 1
                break
    total = sum(counts)
    if total == 0:
        return [0.0] * len(_BUCKETS)
    return [c / total for c in counts]


def _smooth(dist: list[float], eps: float = 1e-3) -> list[float]:
    smoothed = [p + eps for p in dist]
    s = sum(smoothed)
    return [p / s for p in smoothed]


def _kl_divergence(p: list[float], q: list[float]) -> float:
    p = _smooth(p)
    q = _smooth(q)
    return sum(pi * math.log(pi / qi) for pi, qi in zip(p, q, strict=True))


@dataclass
class VoiceMatchResult:
    ok: bool
    kl_divergence: float
    threshold: float
    draft_distribution: list[float]
    sample_distribution: list[float]
    sample_size: int

    def to_feedback(self) -> str:
        if self.ok:
            return ""
        if self.sample_size == 0:
            return (
                "Voice match could not be verified — no voice samples were available. "
                "Lean on the brand-safe generic tone described above."
            )
        return (
            f"Voice match failed: sentence-length distribution diverges from the voice samples "
            f"(KL={self.kl_divergence:.2f}, threshold={self.threshold:.2f}). "
            "Match the rhythm of the samples — vary sentence length the way they do. "
            f"Sample distribution (buckets 1-5, 6-10, 11-15, 16-20, 21-25, 26-30, 31+): "
            f"{[round(x, 2) for x in self.sample_distribution]}. "
            f"Your draft: {[round(x, 2) for x in self.draft_distribution]}."
        )


def validate_voice_match(
    body: str,
    voice_samples: list[str],
    threshold: float = 0.35,
) -> VoiceMatchResult:
    sample_lens: list[int] = []
    for s in voice_samples:
        sample_lens.extend(sentence_lengths(s))
    draft_lens = sentence_lengths(body)

    sample_dist = _bucketize(sample_lens)
    draft_dist = _bucketize(draft_lens)

    if not sample_lens or not draft_lens:
        # No basis to compare — fail-open at low confidence (caller already flagged it).
        return VoiceMatchResult(
            ok=True,
            kl_divergence=0.0,
            threshold=threshold,
            draft_distribution=draft_dist,
            sample_distribution=sample_dist,
            sample_size=len(voice_samples),
        )

    kl = _kl_divergence(draft_dist, sample_dist)
    return VoiceMatchResult(
        ok=kl <= threshold,
        kl_divergence=kl,
        threshold=threshold,
        draft_distribution=draft_dist,
        sample_distribution=sample_dist,
        sample_size=len(voice_samples),
    )
