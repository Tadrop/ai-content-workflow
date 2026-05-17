"""Doc assembler.

Two implementations:
- GoogleDocsAssembler: real Google Docs API
- LocalFileAssembler: writes a markdown file (used in tests + APP_OFFLINE_MODE)

Both ALWAYS prepend the AI_FIRSTDRAFT_BANNER as the first paragraph (styled
HEADING_1). The banner is a P0 invariant — every test that asserts assembled
output checks for it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel

from src.config import get_settings
from src.constants import AI_FIRSTDRAFT_BANNER, LOW_CONFIDENCE_BANNER
from src.drafter.schemas import (
    BlogDraft,
    EmailSequenceDraft,
    LandingDraft,
)
from src.logging_util import get_logger

logger = get_logger(__name__)


@dataclass
class AssembledDoc:
    location: str  # google doc id OR local file path
    banner: str
    low_confidence: bool


class _DocsBackend(Protocol):
    def create(self, *, title: str, body_text: str) -> str: ...


def _render_body(draft: BaseModel) -> str:
    """Render the draft to a single markdown string for the assembler.

    The banner is prepended by the assembler itself — never by this function.
    """
    if isinstance(draft, BlogDraft):
        body = [
            f"# {draft.h1}",
            "",
            f"*Meta description:* {draft.meta_description}",
            "",
            draft.body,
        ]
    elif isinstance(draft, EmailSequenceDraft):
        body = [
            f"# {draft.sequence_name}",
            "",
            draft.body,
        ]
    elif isinstance(draft, LandingDraft):
        body = [
            f"# {draft.h1}",
            "",
            f"_{draft.hero_subhead}_",
            "",
            f"*Meta description:* {draft.meta_description}",
            "",
            draft.body,
            "",
            f"**Primary CTA:** {draft.primary_cta}",
        ]
        if draft.secondary_cta:
            body.append(f"**Secondary CTA:** {draft.secondary_cta}")
    else:
        raise TypeError(f"Cannot render draft of type {type(draft).__name__}")

    if hasattr(draft, "internal_link_suggestions") and draft.internal_link_suggestions:
        body += ["", "## Internal link suggestions"]
        for link in draft.internal_link_suggestions:
            body.append(f"- **{link.anchor_text}** → {link.target_topic}" + (f" — {link.rationale}" if link.rationale else ""))

    if hasattr(draft, "facts_used") and draft.facts_used:
        body += ["", "## Sources used"]
        for fact in draft.facts_used:
            body.append(f"- `{fact.source_id}`: {fact.claim}")

    return "\n".join(body)


def _assemble_with_banner(draft: BaseModel, low_confidence: bool) -> tuple[str, str]:
    """Returns (banner_line, full_body_with_banner)."""
    banner = AI_FIRSTDRAFT_BANNER
    parts = [f"# {banner}", ""]
    if low_confidence:
        parts += [f"> {LOW_CONFIDENCE_BANNER}", ""]
    parts.append(_render_body(draft))
    return banner, "\n".join(parts)


class LocalFileAssembler:
    """Writes a markdown file under APP_OUTPUT_DIR. Used in tests/offline."""

    def __init__(self, output_dir: str | Path | None = None) -> None:
        self.output_dir = Path(output_dir or get_settings().app_output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def assemble(
        self,
        *,
        client_id: str,
        title: str,
        draft: BaseModel,
        low_confidence: bool = False,
    ) -> AssembledDoc:
        banner, body = _assemble_with_banner(draft, low_confidence)
        safe_title = "".join(c if c.isalnum() or c in "-_" else "_" for c in title)[:80]
        path = self.output_dir / f"{client_id}__{safe_title}.md"
        path.write_text(body, encoding="utf-8")
        logger.info(
            "assembler.local",
            extra={
                "client_id": client_id,
                "event": "assembler.local",
                "rule": f"path={path} banner_present=True",
            },
        )
        return AssembledDoc(location=str(path), banner=banner, low_confidence=low_confidence)


class GoogleDocsAssembler:
    """Real Google Docs assembler. Uses a service-account JSON keyfile.

    NOTE: Construction is lazy — Google libs are only imported on first use,
    so tests don't need the google-api-python-client installed.
    """

    def __init__(self, backend: _DocsBackend | None = None) -> None:
        self._backend = backend

    def _get_backend(self) -> _DocsBackend:
        if self._backend is not None:
            return self._backend
        # Lazy import.
        from google.oauth2 import service_account  # type: ignore
        from googleapiclient.discovery import build  # type: ignore

        settings = get_settings()
        if not settings.google_application_credentials:
            raise RuntimeError("GOOGLE_APPLICATION_CREDENTIALS not set.")
        creds = service_account.Credentials.from_service_account_file(
            settings.google_application_credentials,
            scopes=["https://www.googleapis.com/auth/documents", "https://www.googleapis.com/auth/drive"],
        )
        docs = build("docs", "v1", credentials=creds, cache_discovery=False)
        drive = build("drive", "v3", credentials=creds, cache_discovery=False)
        self._backend = _RealGoogleBackend(docs=docs, drive=drive, parent_folder=settings.google_docs_parent_folder_id)
        return self._backend

    def assemble(
        self,
        *,
        client_id: str,
        title: str,
        draft: BaseModel,
        low_confidence: bool = False,
    ) -> AssembledDoc:
        banner, body = _assemble_with_banner(draft, low_confidence)
        backend = self._get_backend()
        doc_id = backend.create(title=f"[{client_id}] {title}", body_text=body)
        logger.info(
            "assembler.gdocs",
            extra={
                "client_id": client_id,
                "event": "assembler.gdocs",
                "rule": f"doc_id={doc_id} banner_present=True",
            },
        )
        return AssembledDoc(location=doc_id, banner=banner, low_confidence=low_confidence)


class _RealGoogleBackend:
    def __init__(self, docs: Any, drive: Any, parent_folder: str) -> None:
        self._docs = docs
        self._drive = drive
        self._parent_folder = parent_folder

    def create(self, *, title: str, body_text: str) -> str:
        doc = self._docs.documents().create(body={"title": title}).execute()
        doc_id = doc["documentId"]
        requests = [
            {"insertText": {"location": {"index": 1}, "text": body_text + "\n"}},
        ]
        self._docs.documents().batchUpdate(documentId=doc_id, body={"requests": requests}).execute()
        if self._parent_folder:
            self._drive.files().update(
                fileId=doc_id, addParents=self._parent_folder, fields="id, parents"
            ).execute()
        return doc_id
