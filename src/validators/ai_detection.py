"""AI-detection-prone phrase validator.

ai_phrases.yaml is the single source of truth. Threshold is per-client.
On reject, returns the list of offending phrases so the drafter can rewrite.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field


@dataclass
class AIDetectionResult:
    ok: bool
    threshold: int
    total_hits: int
    hits: list[tuple[str, int]] = field(default_factory=list)
    taboo_hits: list[str] = field(default_factory=list)

    def to_feedback(self) -> str:
        if self.ok:
            return ""
        parts: list[str] = []
        if self.hits:
            parts.append(
                f"The draft contains {self.total_hits} AI-tell phrase occurrences (threshold: {self.threshold}). "
                "Rewrite each of these to match the voice samples — they read as generic LLM output:\n"
                + "\n".join(f"- \"{p}\" ({n}x)" for p, n in self.hits)
            )
        if self.taboo_hits:
            parts.append(
                "The draft uses client-taboo phrases. Remove them entirely:\n"
                + "\n".join(f"- \"{p}\"" for p in self.taboo_hits)
            )
        return "\n\n".join(parts)


def _count_phrase(text_lower: str, phrase_lower: str) -> int:
    # Word-boundary match so "in the realm of" doesn't match "underrealm of".
    pat = re.compile(r"\b" + re.escape(phrase_lower) + r"\b")
    return len(pat.findall(text_lower))


def validate_ai_detection(
    body: str,
    ai_phrases: list[str],
    taboo_phrases: list[str],
    threshold: int = 2,
) -> AIDetectionResult:
    text_lower = body.lower()
    hits_counter: Counter[str] = Counter()
    for phrase in ai_phrases:
        n = _count_phrase(text_lower, phrase)
        if n > 0:
            hits_counter[phrase] = n

    taboo_hits = [p for p in taboo_phrases if _count_phrase(text_lower, p.lower()) > 0]

    total = sum(hits_counter.values())
    ok = total < threshold and not taboo_hits
    return AIDetectionResult(
        ok=ok,
        threshold=threshold,
        total_hits=total,
        hits=hits_counter.most_common(),
        taboo_hits=taboo_hits,
    )
