"""Hybrid retriever (vector + BM25) with cross-encoder rerank."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path

from app.rag.bm25 import BM25Index
from app.rag.embed import Embedder
from app.rag.reranker import Reranker
from app.rag.store_lance import LanceStore


@dataclass
class Hit:
    text: str
    source: str
    score: float


class HybridRetriever:
    def __init__(self, lance_dir: Path, embed_model: Path, rerank_model: Path) -> None:
        self.embedder = Embedder(embed_model)
        self.store = LanceStore(lance_dir)
        self.bm25 = BM25Index()
        self.reranker = Reranker(rerank_model)
        self._bm25_built = False

    def rebuild_bm25(self, docs: list[dict]) -> None:
        self.bm25.build(docs)
        self._bm25_built = True

    async def retrieve(
        self, query: str, k: int = 5, language: str | None = None, k_candidates: int = 20
    ) -> list[Hit]:
        if not query.strip():
            return []
        # Vector search
        vec = await asyncio.to_thread(self.embedder.embed, [query])
        vec = vec[0]
        v_hits = await asyncio.to_thread(self.store.search, vec, k_candidates, language)

        # BM25 search
        b_hits = self.bm25.search(query, k_candidates) if self._bm25_built else []

        # Merge by id, score = 0.6 cosine_proxy + 0.4 bm25 (normalized)
        merged: dict[str, dict] = {}
        for r in v_hits:
            merged[r["id"]] = {**r, "vscore": -float(r.get("_distance", 1.0)), "bscore": 0.0}
        if b_hits:
            max_b = max(s for _, s in b_hits) or 1.0
            for d, s in b_hits:
                m = merged.setdefault(d["id"], {**d, "vscore": -1.0, "bscore": 0.0})
                m["bscore"] = s / max_b
        ranked = sorted(
            merged.values(), key=lambda r: 0.6 * r["vscore"] + 0.4 * r["bscore"], reverse=True
        )[:k_candidates]

        # Rerank
        top = self.reranker.rerank(query, ranked, top_k=k)
        return [Hit(text=r["text"], source=r.get("source", ""), score=float(r.get("vscore", 0.0))) for r in top]
