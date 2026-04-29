"""bge-m3 ONNX embedder.

If the ONNX model is not available, we fall back to a deterministic
hashing embedder so the system still functions for tests.
"""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

import numpy as np

log = logging.getLogger("rag.embed")

DIM = 1024


class Embedder:
    def __init__(self, model_path: Path) -> None:
        self.model_path = Path(model_path)
        self._sess = None
        self._tokenizer = None
        try:
            import onnxruntime as ort
            from transformers import AutoTokenizer

            if (self.model_path / "model.onnx").exists():
                providers = ["CPUExecutionProvider"]
                self._sess = ort.InferenceSession(str(self.model_path / "model.onnx"), providers=providers)
                self._tokenizer = AutoTokenizer.from_pretrained(str(self.model_path))
                log.info("Loaded bge-m3 ONNX from %s", self.model_path)
        except Exception as e:
            log.warning("Embedder fallback to hashing (%s)", e)

    def _hash_embed(self, text: str) -> np.ndarray:
        # Deterministic; not semantically meaningful, but stable for dev.
        v = np.zeros(DIM, dtype=np.float32)
        for tok in text.lower().split():
            h = int(hashlib.sha1(tok.encode()).hexdigest()[:8], 16)
            v[h % DIM] += 1.0
        n = np.linalg.norm(v)
        if n > 0:
            v /= n
        return v

    def embed(self, texts: list[str]) -> np.ndarray:
        if self._sess is None or self._tokenizer is None:
            return np.stack([self._hash_embed(t) for t in texts])
        enc = self._tokenizer(texts, padding=True, truncation=True, max_length=512, return_tensors="np")
        out = self._sess.run(None, {k: v for k, v in enc.items() if k in {i.name for i in self._sess.get_inputs()}})
        last = out[0]  # [B, T, D]
        # Mean-pool with mask
        mask = enc["attention_mask"][:, :, None].astype(np.float32)
        pooled = (last * mask).sum(axis=1) / np.clip(mask.sum(axis=1), 1e-6, None)
        # L2 normalize
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        return pooled / np.clip(norms, 1e-6, None)
