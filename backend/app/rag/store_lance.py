"""LanceDB-backed vector store with simple metadata filters."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np

log = logging.getLogger("rag.store")

TABLE = "kb_chunks"
DIM = 1024


class LanceStore:
    def __init__(self, lance_dir: Path) -> None:
        self.lance_dir = Path(lance_dir)
        self.lance_dir.mkdir(parents=True, exist_ok=True)
        import lancedb

        self._db = lancedb.connect(str(self.lance_dir))
        if TABLE not in self._db.table_names():
            import pyarrow as pa

            schema = pa.schema([
                pa.field("id", pa.string()),
                pa.field("text", pa.string()),
                pa.field("source", pa.string()),
                pa.field("language", pa.string()),
                pa.field("tags", pa.string()),  # comma-separated
                pa.field("vector", pa.list_(pa.float32(), DIM)),
            ])
            self._db.create_table(TABLE, schema=schema)
        self._tbl = self._db.open_table(TABLE)

    def upsert(self, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        # Lance does not support upsert by id without merge; use add then dedupe periodically.
        self._tbl.add(rows)

    def search(
        self,
        query_vec: np.ndarray,
        k: int = 20,
        language: str | None = None,
    ) -> list[dict]:
        q = self._tbl.search(query_vec.tolist())
        if language:
            q = q.where(f"language = '{language}' OR language = ''")
        return q.limit(k).to_list()

    def count(self) -> int:
        return self._tbl.count_rows()
