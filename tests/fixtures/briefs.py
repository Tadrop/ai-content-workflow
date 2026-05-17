"""Synthetic briefs."""

from __future__ import annotations

from typing import Any


def sample_brief(client_id: str, fmt: str = "blog", **overrides: Any) -> dict[str, Any]:
    defaults = {
        "client_id": client_id,
        "topic": "How small businesses can prepare for an audit",
        "format": fmt,
        "keyword": "audit preparation",
        "length": "1500 words",
        "audience": "Small business owners with 5-50 employees",
        "cta": "Book a free 30-minute consultation",
        "brief_notes": "Conversational tone. Reference our 2024 SMB tax report.",
    }
    defaults.update(overrides)
    return defaults
