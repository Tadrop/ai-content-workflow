"""Style-signal extraction from voice samples.

Produces sentence-length distribution + vocabulary richness + cadence markers.
The drafter receives both raw samples AND these signals — the signals are
human-readable instructions for the model.
"""

from __future__ import annotations

import re
import statistics
from collections.abc import Iterable
from dataclasses import dataclass, field

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'(])")
_WORD_RE = re.compile(r"[a-zA-Z']+")


def split_sentences(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    parts = _SENTENCE_SPLIT_RE.split(text)
    return [p.strip() for p in parts if p.strip()]


def sentence_lengths(text: str) -> list[int]:
    """Sentence length in words. Used by both profiler and voice-match validator."""
    return [len(_WORD_RE.findall(s)) for s in split_sentences(text)]


@dataclass
class StyleSignals:
    """Human-readable style fingerprint passed into the drafter prompt."""

    mean_sentence_length: float = 0.0
    median_sentence_length: float = 0.0
    stdev_sentence_length: float = 0.0
    short_sentence_ratio: float = 0.0  # fraction <= 8 words
    long_sentence_ratio: float = 0.0  # fraction >= 25 words
    type_token_ratio: float = 0.0  # vocab richness
    sample_count: int = 0
    common_openings: list[str] = field(default_factory=list)

    def to_prompt_dict(self) -> dict[str, str]:
        """Compact, model-readable summary."""
        return {
            "mean_sentence_length_words": f"{self.mean_sentence_length:.1f}",
            "median_sentence_length_words": f"{self.median_sentence_length:.1f}",
            "stdev_sentence_length_words": f"{self.stdev_sentence_length:.1f}",
            "short_sentences_fraction": f"{self.short_sentence_ratio:.2f}",
            "long_sentences_fraction": f"{self.long_sentence_ratio:.2f}",
            "type_token_ratio": f"{self.type_token_ratio:.2f}",
            "sample_count": str(self.sample_count),
            "common_paragraph_openings": ", ".join(self.common_openings) or "(varies)",
        }


def extract_style_signals(samples: Iterable[str]) -> StyleSignals:
    texts = [s for s in samples if s and s.strip()]
    if not texts:
        return StyleSignals()

    all_lens: list[int] = []
    all_words: list[str] = []
    openings: list[str] = []

    for t in texts:
        lens = sentence_lengths(t)
        all_lens.extend(lens)
        all_words.extend(w.lower() for w in _WORD_RE.findall(t))
        paras = [p.strip() for p in t.split("\n\n") if p.strip()]
        for p in paras:
            first_words = _WORD_RE.findall(p)[:2]
            if first_words:
                openings.append(" ".join(first_words).lower())

    if not all_lens:
        return StyleSignals(sample_count=len(texts))

    mean_len = statistics.fmean(all_lens)
    median_len = statistics.median(all_lens)
    stdev_len = statistics.pstdev(all_lens) if len(all_lens) > 1 else 0.0
    short_ratio = sum(1 for n in all_lens if n <= 8) / len(all_lens)
    long_ratio = sum(1 for n in all_lens if n >= 25) / len(all_lens)
    ttr = len(set(all_words)) / len(all_words) if all_words else 0.0

    # Most common 2-word paragraph openings, top 3
    from collections import Counter

    top_openings = [o for o, _ in Counter(openings).most_common(3)]

    return StyleSignals(
        mean_sentence_length=mean_len,
        median_sentence_length=median_len,
        stdev_sentence_length=stdev_len,
        short_sentence_ratio=short_ratio,
        long_sentence_ratio=long_ratio,
        type_token_ratio=ttr,
        sample_count=len(texts),
        common_openings=top_openings,
    )
