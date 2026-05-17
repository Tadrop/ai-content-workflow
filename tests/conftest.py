"""Pytest fixtures: point everything at the repo's config + isolate stores."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from src.config import ClientConfig, load_ai_phrases, load_client_config
from src.config.loader import get_settings
from src.drafter.base import ClaudeDrafter
from src.kb import KnowledgeBaseRetriever
from src.pipeline import PipelineDeps
from src.plagiarism import StubPlagiarismClient
from src.voice import VoiceRetriever
from src.voice.retriever import InMemoryVectorStore, StubEmbedder
from tests.fixtures import (
    FakeAnthropicClient,
    fintech_kb_facts,
    fintech_voice_samples,
    wellness_kb_facts,
    wellness_voice_samples,
)


@pytest.fixture(scope="session", autouse=True)
def _env_setup() -> Iterator[None]:
    """Point config_dir at the repo root, force offline mode."""
    repo_root = Path(__file__).resolve().parents[1]
    os.environ.setdefault("APP_CONFIG_DIR", str(repo_root / "config"))
    os.environ.setdefault("APP_OFFLINE_MODE", "true")
    os.environ.setdefault("APP_OUTPUT_DIR", str(repo_root / "output" / "tests"))
    os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-not-used")
    get_settings.cache_clear()
    yield


@pytest.fixture
def shared_store() -> InMemoryVectorStore:
    return InMemoryVectorStore()


@pytest.fixture
def shared_embedder() -> StubEmbedder:
    return StubEmbedder()


@pytest.fixture
def fintech_client() -> ClientConfig:
    return load_client_config("fintech_demo")


@pytest.fixture
def wellness_client() -> ClientConfig:
    return load_client_config("wellness_demo")


@pytest.fixture
def voice_retriever(shared_store: InMemoryVectorStore, shared_embedder: StubEmbedder) -> VoiceRetriever:
    return VoiceRetriever(store=shared_store, embedder=shared_embedder)


@pytest.fixture
def kb_retriever(shared_store: InMemoryVectorStore, shared_embedder: StubEmbedder) -> KnowledgeBaseRetriever:
    return KnowledgeBaseRetriever(store=shared_store, embedder=shared_embedder)


@pytest.fixture
def seeded_retrievers(
    voice_retriever: VoiceRetriever,
    kb_retriever: KnowledgeBaseRetriever,
    fintech_client: ClientConfig,
    wellness_client: ClientConfig,
) -> tuple[VoiceRetriever, KnowledgeBaseRetriever]:
    voice_retriever.index_samples(fintech_client, fintech_voice_samples())
    voice_retriever.index_samples(wellness_client, wellness_voice_samples())
    kb_retriever.index_facts(fintech_client, fintech_kb_facts())
    kb_retriever.index_facts(wellness_client, wellness_kb_facts())
    return voice_retriever, kb_retriever


@pytest.fixture
def ai_phrases() -> list[str]:
    return load_ai_phrases()


@pytest.fixture
def fake_anthropic() -> FakeAnthropicClient:
    return FakeAnthropicClient()


@pytest.fixture
def drafter(fake_anthropic: FakeAnthropicClient) -> ClaudeDrafter:
    return ClaudeDrafter(client=fake_anthropic, model="claude-opus-4-7", max_tokens=4096)


@pytest.fixture
def pipeline_deps(
    drafter: ClaudeDrafter,
    seeded_retrievers: tuple[VoiceRetriever, KnowledgeBaseRetriever],
    tmp_path: Path,
) -> PipelineDeps:
    from src.assembler import LocalFileAssembler

    voice, kb = seeded_retrievers
    return PipelineDeps(
        drafter=drafter,
        voice=voice,
        kb=kb,
        plagiarism=StubPlagiarismClient(),
        assembler=LocalFileAssembler(output_dir=tmp_path),
    )
