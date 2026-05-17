"""Voice retriever: per-client Pinecone namespace.

Per-client isolation: namespace is keyed on client_id. A retrieve for client A
NEVER queries client B's namespace, even if pinecone credentials are shared.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Protocol

from src.config import ClientConfig, get_settings
from src.logging_util import get_logger

logger = get_logger(__name__)


class _VectorStore(Protocol):
    def upsert(self, namespace: str, vectors: list[dict[str, Any]]) -> None: ...
    def query(self, namespace: str, vector: list[float], top_k: int) -> list[dict[str, Any]]: ...


class _Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class InMemoryVectorStore:
    """Stub used in tests and APP_OFFLINE_MODE.

    Per-namespace dict — provides the same isolation guarantee as Pinecone.
    """

    def __init__(self) -> None:
        self._data: dict[str, list[dict[str, Any]]] = {}

    def upsert(self, namespace: str, vectors: list[dict[str, Any]]) -> None:
        self._data.setdefault(namespace, []).extend(vectors)

    def query(self, namespace: str, vector: list[float], top_k: int) -> list[dict[str, Any]]:
        items = self._data.get(namespace, [])
        # Trivial scoring: cosine on the first dim for stability in tests.
        def score(v: dict[str, Any]) -> float:
            stored = v.get("values", [])
            if not stored or not vector:
                return 0.0
            n = min(len(stored), len(vector))
            return sum(a * b for a, b in zip(stored[:n], vector[:n], strict=False))

        ranked = sorted(items, key=score, reverse=True)
        return ranked[:top_k]

    def list_namespaces(self) -> list[str]:
        return list(self._data.keys())


class StubEmbedder:
    """Deterministic hash-based embedder for tests. Not for production."""

    def __init__(self, dim: int = 64) -> None:
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for t in texts:
            vec = [0.0] * self.dim
            for i, ch in enumerate(t[:512]):
                vec[i % self.dim] += (ord(ch) % 17) / 17.0
            out.append(vec)
        return out


class VoiceRetriever:
    """Loads voice samples for a client from a per-client namespace."""

    def __init__(
        self,
        store: _VectorStore | None = None,
        embedder: _Embedder | None = None,
    ) -> None:
        settings = get_settings()
        self._offline = settings.app_offline_mode or store is not None
        self._store = store or InMemoryVectorStore()
        self._embedder = embedder or StubEmbedder()

    def index_samples(
        self, client: ClientConfig, samples: Iterable[dict[str, Any]]
    ) -> int:
        samples = list(samples)
        if not samples:
            return 0
        texts = [s["text"] for s in samples]
        vectors = self._embedder.embed(texts)
        payload = [
            {
                "id": s.get("id", f"{client.client_id}-{i}"),
                "values": vec,
                "metadata": {
                    "text": s["text"],
                    "title": s.get("title", f"Sample {i + 1}"),
                    "client_id": client.client_id,
                },
            }
            for i, (s, vec) in enumerate(zip(samples, vectors, strict=True))
        ]
        self._store.upsert(client.voice_namespace, payload)
        logger.info(
            "voice.indexed",
            extra={
                "client_id": client.client_id,
                "event": "voice.indexed",
                "rule": f"count={len(payload)} namespace={client.voice_namespace}",
            },
        )
        return len(payload)

    def retrieve(
        self,
        client: ClientConfig,
        query_text: str,
        top_k: int = 5,
        requesting_client_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve top-k voice samples for client.

        `requesting_client_id` enforces the isolation invariant: if a caller
        in client A's context asks for client B's samples, raise. Tests
        depend on this — see test_voice_isolation.
        """
        client.assert_isolation(requesting_client_id or client.client_id)
        if not query_text.strip():
            return []
        vec = self._embedder.embed([query_text])[0]
        hits = self._store.query(client.voice_namespace, vec, top_k)
        results = [
            {
                "id": h.get("id"),
                "title": h.get("metadata", {}).get("title", ""),
                "text": h.get("metadata", {}).get("text", ""),
            }
            for h in hits
            # Defensive: drop any record that doesn't belong to this client.
            if h.get("metadata", {}).get("client_id") == client.client_id
        ]
        logger.info(
            "voice.retrieved",
            extra={
                "client_id": client.client_id,
                "event": "voice.retrieved",
                "rule": f"hits={len(results)} top_k={top_k}",
            },
        )
        return results
