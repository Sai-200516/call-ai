"""Document ingestion: PDF/DOCX/MD/TXT/CSV -> chunks -> embed -> store.

Chunking is header-aware with a 350-token target and 50-token overlap.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
from pathlib import Path

from app.rag.retriever import HybridRetriever

log = logging.getLogger("rag.ingest")

CHUNK_TARGET_WORDS = 260   # ~350 tokens
CHUNK_OVERLAP_WORDS = 40


def _read_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md"}:
        return path.read_text(encoding="utf-8", errors="ignore")
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        return "\n\n".join((p.extract_text() or "") for p in reader.pages)
    if suffix == ".docx":
        import docx  # python-docx

        d = docx.Document(str(path))
        return "\n".join(p.text for p in d.paragraphs)
    if suffix == ".csv":
        return path.read_text(encoding="utf-8", errors="ignore")
    if suffix in {".html", ".htm"}:
        try:
            from unstructured.partition.html import partition_html  # type: ignore

            els = partition_html(filename=str(path))
            return "\n".join(getattr(e, "text", "") for e in els)
        except Exception:
            return path.read_text(encoding="utf-8", errors="ignore")
    log.warning("Unsupported file type: %s", path)
    return ""


def _split(text: str) -> list[str]:
    # Header-aware: split by markdown headers first, then by paragraph, then word-window.
    blocks = re.split(r"(?m)^#{1,6}\s+", text) if text else []
    chunks: list[str] = []
    for block in blocks if blocks else [text]:
        words = block.split()
        if not words:
            continue
        i = 0
        while i < len(words):
            piece = " ".join(words[i:i + CHUNK_TARGET_WORDS]).strip()
            if piece:
                chunks.append(piece)
            i += CHUNK_TARGET_WORDS - CHUNK_OVERLAP_WORDS
    return chunks


async def ingest_path(retriever: HybridRetriever, path: Path, language: str = "", tags: str = "") -> int:
    if path.is_dir():
        total = 0
        for p in path.rglob("*"):
            if p.is_file() and p.suffix.lower() in {".pdf", ".docx", ".md", ".txt", ".csv", ".html", ".htm"}:
                total += await ingest_path(retriever, p, language, tags)
        return total

    text = _read_text(path)
    if not text.strip():
        return 0
    chunks = _split(text)
    if not chunks:
        return 0
    vecs = await asyncio.to_thread(retriever.embedder.embed, chunks)
    rows = []
    for chunk, vec in zip(chunks, vecs):
        cid = hashlib.sha1(f"{path}:{chunk[:64]}".encode()).hexdigest()
        rows.append({
            "id": cid,
            "text": chunk,
            "source": str(path.name),
            "language": language,
            "tags": tags,
            "vector": vec.astype("float32").tolist(),
        })
    await asyncio.to_thread(retriever.store.upsert, rows)

    # Refresh BM25 from the full corpus periodically.
    all_docs = await asyncio.to_thread(
        lambda: retriever.store._tbl.to_pandas()[["id", "text", "source"]].to_dict("records")
    )
    retriever.rebuild_bm25(all_docs)
    log.info("Ingested %d chunks from %s", len(rows), path)
    return len(rows)
