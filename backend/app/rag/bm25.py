"""Lightweight in-memory BM25 over current chunk set.

For v0 we keep BM25 in-memory and rebuild on ingest. Move to tantivy
when corpora exceed ~50k chunks.
"""
from __future__ import annotations

from rank_bm25 import BM25Okapi


class BM25Index:
    def __init__(self) -> None:
        self._docs: list[dict] = []
        self._bm25: BM25Okapi | None = None

    def build(self, docs: list[dict]) -> None:
        self._docs = docs
        tokenized = [d["text"].lower().split() for d in docs]
        self._bm25 = BM25Okapi(tokenized) if tokenized else None

    def search(self, query: str, k: int = 20) -> list[tuple[dict, float]]:
        if not self._bm25 or not self._docs:
            return []
        scores = self._bm25.get_scores(query.lower().split())
        idx = scores.argsort()[::-1][:k]
        return [(self._docs[i], float(scores[i])) for i in idx]
