"""Optional ONNX cross-encoder reranker (bge-reranker-v2-m3).

Falls back to identity rerank if the model is missing.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

log = logging.getLogger("rag.rerank")


class Reranker:
    def __init__(self, model_path: Path) -> None:
        self.model_path = Path(model_path)
        self._sess = None
        self._tokenizer = None
        try:
            import onnxruntime as ort
            from transformers import AutoTokenizer

            if (self.model_path / "model.onnx").exists():
                self._sess = ort.InferenceSession(
                    str(self.model_path / "model.onnx"), providers=["CPUExecutionProvider"]
                )
                self._tokenizer = AutoTokenizer.from_pretrained(str(self.model_path))
        except Exception as e:
            log.warning("Reranker fallback to identity (%s)", e)

    def rerank(self, query: str, candidates: list[dict], top_k: int = 5) -> list[dict]:
        if self._sess is None or not candidates:
            return candidates[:top_k]
        pairs = [(query, c["text"]) for c in candidates]
        enc = self._tokenizer(
            [p[0] for p in pairs], [p[1] for p in pairs],
            padding=True, truncation=True, max_length=512, return_tensors="np",
        )
        out = self._sess.run(None, {k: v for k, v in enc.items() if k in {i.name for i in self._sess.get_inputs()}})
        scores = out[0].squeeze(-1) if out[0].ndim > 1 else out[0]
        order = np.argsort(scores)[::-1][:top_k]
        return [candidates[i] for i in order]
