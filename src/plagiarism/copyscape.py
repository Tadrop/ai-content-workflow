"""Copyscape integration.

Uses Copyscape's text-search endpoint (HTTPS). Match percentage threshold is
configurable per client. A failure does NOT mean we ship — it means we flag
for human review before saving to Google Docs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from src.config import get_settings
from src.logging_util import get_logger

logger = get_logger(__name__)


@dataclass
class PlagiarismMatch:
    url: str
    title: str
    matched_words: int
    percent_matched: int


@dataclass
class PlagiarismCheck:
    clean: bool
    threshold_percent: int
    matches: list[PlagiarismMatch] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    def to_feedback(self) -> str:
        if self.clean:
            return ""
        return (
            f"Plagiarism check flagged {len(self.matches)} match(es) above {self.threshold_percent}% — "
            "do NOT save to Google Doc. Route to a human reviewer."
        )


class _PlagiarismClient(Protocol):
    def check(self, text: str, *, threshold_percent: int) -> PlagiarismCheck: ...


class CopyscapeClient:
    """Real Copyscape client. Requires COPYSCAPE_USERNAME + COPYSCAPE_API_KEY."""

    ENDPOINT = "https://www.copyscape.com/api/"

    def __init__(self, username: str | None = None, api_key: str | None = None, http: httpx.Client | None = None) -> None:
        settings = get_settings()
        self.username = username or settings.copyscape_username
        self.api_key = api_key or settings.copyscape_api_key
        self._http = http or httpx.Client(timeout=30.0)

    def check(self, text: str, *, threshold_percent: int) -> PlagiarismCheck:
        if not self.username or not self.api_key:
            raise RuntimeError(
                "Copyscape credentials missing. Set COPYSCAPE_USERNAME and COPYSCAPE_API_KEY."
            )
        params = {
            "u": self.username,
            "k": self.api_key,
            "o": "csearch",
            "e": "UTF-8",
            "c": "10",
            "f": "json",
            "t": text,
        }
        try:
            resp = self._http.post(self.ENDPOINT, data=params)
            resp.raise_for_status()
            payload = resp.json()
        except httpx.HTTPError as exc:
            logger.error(
                "plagiarism.error",
                extra={"event": "plagiarism.error", "rule": f"{exc!r}"},
            )
            raise

        matches: list[PlagiarismMatch] = []
        for raw in payload.get("result", []):
            pm = PlagiarismMatch(
                url=raw.get("url", ""),
                title=raw.get("title", ""),
                matched_words=int(raw.get("minwordsmatched") or raw.get("wordsmatched") or 0),
                percent_matched=int(raw.get("percentmatched", 0)),
            )
            if pm.percent_matched >= threshold_percent:
                matches.append(pm)

        return PlagiarismCheck(
            clean=not matches,
            threshold_percent=threshold_percent,
            matches=matches,
            raw=payload,
        )


class StubPlagiarismClient:
    """Test stub. Returns clean unless `flagged_substring` is in the text."""

    def __init__(self, flagged_substring: str | None = None) -> None:
        self.flagged_substring = flagged_substring

    def check(self, text: str, *, threshold_percent: int) -> PlagiarismCheck:
        if self.flagged_substring and self.flagged_substring in text:
            return PlagiarismCheck(
                clean=False,
                threshold_percent=threshold_percent,
                matches=[
                    PlagiarismMatch(
                        url="https://example.com/cached",
                        title="Stub flagged match",
                        matched_words=42,
                        percent_matched=threshold_percent + 5,
                    )
                ],
            )
        return PlagiarismCheck(clean=True, threshold_percent=threshold_percent)
