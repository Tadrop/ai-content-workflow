"""Knowledge base retriever: per-client KB namespace.

Each retrieved chunk must carry a source citation. The drafter's
source-citation validator enforces that every fact in the body traces back
to one of these chunks.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from src.config import ClientConfig
from src.logging_util import get_logger
from src.voice.retriever import InMemoryVectorStore, StubEmbedder, _Embedder, _VectorStore

logger = get_logger(__name__)


@dataclass
class KBChunk:
    source_id: str
    text: str
    citation: str  # human-readable citation (URL, page, internal doc id, etc.)
    client_id: str

    def to_drafter_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "text": self.text,
            "citation": self.citation,
        }


class KnowledgeBaseRetriever:
    def __init__(
        self,
        store: _VectorStore | None = None,
        embedder: _Embedder | None = None,
    ) -> None:
        self._store = store or InMemoryVectorStore()
        self._embedder = embedder or StubEmbedder()

    def index_facts(self, client: ClientConfig, facts: Iterable[dict[str, Any]]) -> int:
        facts = list(facts)
        if not facts:
            return 0
        for f in facts:
            for key in ("source_id", "text", "citation"):
                if not f.get(key):
                    raise ValueError(f"KB fact missing required field '{key}': {f!r}")
        vectors = self._embedder.embed([f["text"] for f in facts])
        payload = [
            {
                "id": f["source_id"],
                "values": vec,
                "metadata": {
                    "text": f["text"],
                    "citation": f["citation"],
                    "source_id": f["source_id"],
                    "client_id": client.client_id,
                },
            }
            for f, vec in zip(facts, vectors, strict=True)
        ]
        self._store.upsert(client.kb_namespace, payload)
        logger.info(
            "kb.indexed",
            extra={
                "client_id": client.client_id,
                "event": "kb.indexed",
                "rule": f"count={len(payload)} namespace={client.kb_namespace}",
            },
        )
        return len(payload)

    def retrieve(
        self,
        client: ClientConfig,
        query_text: str,
        top_k: int = 5,
        requesting_client_id: str | None = None,
    ) -> list[KBChunk]:
        client.assert_isolation(requesting_client_id or client.client_id)
        if not query_text.strip():
            return []
        vec = self._embedder.embed([query_text])[0]
        hits = self._store.query(client.kb_namespace, vec, top_k)
        results: list[KBChunk] = []
        for h in hits:
            meta = h.get("metadata", {})
            if meta.get("client_id") != client.client_id:
                continue
            results.append(
                KBChunk(
                    source_id=meta.get("source_id") or h.get("id", ""),
                    text=meta.get("text", ""),
                    citation=meta.get("citation", ""),
                    client_id=client.client_id,
                )
            )
        logger.info(
            "kb.retrieved",
            extra={
                "client_id": client.client_id,
                "event": "kb.retrieved",
                "rule": f"hits={len(results)} top_k={top_k}",
            },
        )
        return results
