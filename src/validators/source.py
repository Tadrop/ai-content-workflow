"""Source-citation validator.

Every numeric fact, statistic, or quoted line in the draft body must reference
an entry in facts_used[], AND every entry there must trace to a retrieved KB
chunk. This is the anti-fabrication guard — DO NOT relax it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.kb.retriever import KBChunk

# Numeric stats: "23%", "$1.4M", "3.5x", "2024", "42 percent", "1,200 customers"
_STAT_PATTERNS = [
    re.compile(r"\b\d{1,3}(?:[,.]\d{3})*(?:\.\d+)?\s*%"),
    re.compile(r"\$\d{1,3}(?:[,.]\d{3})*(?:\.\d+)?\s*(?:[kmbt]|million|billion|thousand|trillion)?\b", re.IGNORECASE),
    re.compile(r"\b\d{1,3}(?:[,.]\d{3})*(?:\.\d+)?\s*(?:percent|per\s*cent)\b", re.IGNORECASE),
    re.compile(r"\b\d+(?:\.\d+)?x\b"),
    re.compile(r"\b\d{1,3}(?:[,.]\d{3})+\b"),  # large integers with separators
]
# Quoted lines (straight or smart quotes), 5+ chars between quotes
_QUOTE_RE = re.compile(r'[\"“]([^"“”]{5,})[\"”]')


@dataclass
class SourceValidationResult:
    ok: bool
    unsourced_stats: list[str] = field(default_factory=list)
    unsourced_quotes: list[str] = field(default_factory=list)
    orphan_citations: list[str] = field(default_factory=list)  # facts_used[].source_id not in KB

    def to_feedback(self) -> str:
        if self.ok:
            return ""
        parts: list[str] = []
        if self.unsourced_stats:
            parts.append(
                "The following statistics or numeric claims appear in the body but are not in facts_used[] or "
                "do not match any KB chunk. Remove them OR rewrite the sentences without the numbers:\n"
                + "\n".join(f"- {s}" for s in self.unsourced_stats)
            )
        if self.unsourced_quotes:
            parts.append(
                "The following quoted lines have no source. Remove the quotes (paraphrase without attribution) "
                "OR remove the sentence entirely:\n"
                + "\n".join(f"- {q}" for q in self.unsourced_quotes)
            )
        if self.orphan_citations:
            parts.append(
                "These facts_used[] entries reference source_ids that are NOT in the supplied knowledge base. "
                "Either cite a real source_id or drop the claim:\n"
                + "\n".join(f"- {sid}" for sid in self.orphan_citations)
            )
        return "\n\n".join(parts)


def _extract_stats(text: str) -> list[str]:
    found: list[str] = []
    for pat in _STAT_PATTERNS:
        for m in pat.finditer(text):
            s = m.group(0).strip()
            if s and s not in found:
                found.append(s)
    return found


def _extract_quotes(text: str) -> list[str]:
    return [m.group(1).strip() for m in _QUOTE_RE.finditer(text)]


def _stat_is_sourced(stat: str, facts_used: list, kb_text_blob: str) -> bool:
    # Either the stat appears in a fact_used.claim/excerpt that traces to a real KB id...
    needle = stat.lower().replace(" ", "")
    for fact in facts_used:
        claim = (fact.claim + " " + fact.source_excerpt).lower().replace(" ", "")
        if needle in claim:
            return True
    # ...or it appears in the KB text directly (defensive — a fact may be lightly paraphrased).
    return needle in kb_text_blob.lower().replace(" ", "")


def validate_source_citations(body: str, facts_used: list, kb_chunks: list[KBChunk]) -> SourceValidationResult:
    """Run the full anti-fabrication check.

    Args:
        body: the draft body (markdown text).
        facts_used: list of FactReference (pydantic) objects from the draft.
        kb_chunks: the KB chunks supplied to the drafter (ground truth).
    """
    valid_source_ids = {c.source_id for c in kb_chunks}
    kb_text_blob = "\n".join(c.text for c in kb_chunks)

    orphans = [f.source_id for f in facts_used if f.source_id not in valid_source_ids]

    unsourced_stats: list[str] = []
    for stat in _extract_stats(body):
        if not _stat_is_sourced(stat, facts_used, kb_text_blob):
            unsourced_stats.append(stat)

    unsourced_quotes: list[str] = []
    for q in _extract_quotes(body):
        haystack = " ".join(f.source_excerpt for f in facts_used) + " " + kb_text_blob
        if q.lower() not in haystack.lower():
            unsourced_quotes.append(q)

    ok = not (unsourced_stats or unsourced_quotes or orphans)
    return SourceValidationResult(
        ok=ok,
        unsourced_stats=unsourced_stats,
        unsourced_quotes=unsourced_quotes,
        orphan_citations=orphans,
    )
