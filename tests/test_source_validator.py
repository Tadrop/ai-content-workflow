"""Source-citation validator tests.

CLAUDE.md required: "stat without KB source is rejected".
"""

from __future__ import annotations

from src.kb.retriever import KBChunk
from src.validators import validate_source_citations
from tests.fixtures import fintech_kb_facts
from tests.fixtures.fakes import make_blog_response


def _chunks() -> list[KBChunk]:
    return [
        KBChunk(source_id=f["source_id"], text=f["text"], citation=f["citation"], client_id="fintech_demo")
        for f in fintech_kb_facts()
    ]


def test_clean_draft_passes_source_validator() -> None:
    draft = make_blog_response()
    res = validate_source_citations(draft.body, draft.facts_used, _chunks())
    assert res.ok, res.to_feedback()
    assert res.unsourced_stats == []
    assert res.unsourced_quotes == []
    assert res.orphan_citations == []


def test_stat_without_kb_source_is_rejected() -> None:
    """REQUIRED by CLAUDE.md §9."""
    draft = make_blog_response(include_unsourced_stat=True)
    res = validate_source_citations(draft.body, draft.facts_used, _chunks())
    assert not res.ok
    assert any("73%" in s for s in res.unsourced_stats), res.unsourced_stats
    feedback = res.to_feedback()
    assert "73%" in feedback


def test_orphan_citation_is_rejected() -> None:
    draft = make_blog_response(add_orphan_citation=True)
    res = validate_source_citations(draft.body, draft.facts_used, _chunks())
    assert not res.ok
    assert "this-source-does-not-exist" in res.orphan_citations


def test_quoted_line_without_source_is_rejected() -> None:
    body = (
        'The advisor said "we will guarantee your returns next quarter" — but that quote has no source.\n\n'
        "The rest of the article is fine."
    )
    res = validate_source_citations(body, [], _chunks())
    assert not res.ok
    assert any("guarantee your returns" in q for q in res.unsourced_quotes)
