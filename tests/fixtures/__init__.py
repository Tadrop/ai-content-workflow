"""Synthetic test fixtures per client. No real client data."""

from tests.fixtures.briefs import sample_brief
from tests.fixtures.fakes import (
    FakeAnthropicClient,
    FakeDraftBuilder,
    make_blog_response,
)
from tests.fixtures.kb_facts import fintech_kb_facts, wellness_kb_facts
from tests.fixtures.voice_samples import (
    fintech_voice_samples,
    wellness_voice_samples,
)

__all__ = [
    "FakeAnthropicClient",
    "FakeDraftBuilder",
    "fintech_kb_facts",
    "fintech_voice_samples",
    "make_blog_response",
    "sample_brief",
    "wellness_kb_facts",
    "wellness_voice_samples",
]
