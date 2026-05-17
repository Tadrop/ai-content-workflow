"""Banner-present tests.

CLAUDE.md required: "banner present in every assembled Google Doc".

P0 invariant — every format, every client, every assembly path must carry
the banner. We test both the LocalFileAssembler (file body) and check that
GoogleDocsAssembler's _assemble_with_banner helper renders the same thing.
"""

from __future__ import annotations

from pathlib import Path

from src.assembler import LocalFileAssembler
from src.assembler.google_docs import _assemble_with_banner
from src.constants import AI_FIRSTDRAFT_BANNER, LOW_CONFIDENCE_BANNER
from tests.fixtures.fakes import (
    make_blog_response,
    make_email_response,
    make_landing_response,
)


def test_blog_assembled_doc_has_banner(tmp_path: Path) -> None:
    assembler = LocalFileAssembler(output_dir=tmp_path)
    out = assembler.assemble(client_id="fintech_demo", title="blog test", draft=make_blog_response())
    body = Path(out.location).read_text(encoding="utf-8")
    assert body.startswith(f"# {AI_FIRSTDRAFT_BANNER}"), body[:200]
    assert out.banner == AI_FIRSTDRAFT_BANNER


def test_email_assembled_doc_has_banner(tmp_path: Path) -> None:
    assembler = LocalFileAssembler(output_dir=tmp_path)
    out = assembler.assemble(client_id="wellness_demo", title="email test", draft=make_email_response())
    body = Path(out.location).read_text(encoding="utf-8")
    assert AI_FIRSTDRAFT_BANNER in body
    assert out.banner == AI_FIRSTDRAFT_BANNER


def test_landing_assembled_doc_has_banner(tmp_path: Path) -> None:
    assembler = LocalFileAssembler(output_dir=tmp_path)
    out = assembler.assemble(client_id="fintech_demo", title="landing test", draft=make_landing_response())
    body = Path(out.location).read_text(encoding="utf-8")
    assert AI_FIRSTDRAFT_BANNER in body


def test_low_confidence_banner_when_flagged(tmp_path: Path) -> None:
    assembler = LocalFileAssembler(output_dir=tmp_path)
    out = assembler.assemble(
        client_id="fintech_demo",
        title="cold start",
        draft=make_blog_response(),
        low_confidence=True,
    )
    body = Path(out.location).read_text(encoding="utf-8")
    assert LOW_CONFIDENCE_BANNER in body
    assert out.low_confidence is True


def test_google_docs_renderer_includes_banner() -> None:
    """The GDocs path uses the same _assemble_with_banner helper — verify here."""
    banner, body = _assemble_with_banner(make_blog_response(), low_confidence=False)
    assert banner == AI_FIRSTDRAFT_BANNER
    assert body.startswith(f"# {AI_FIRSTDRAFT_BANNER}")
