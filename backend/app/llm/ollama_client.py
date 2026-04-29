"""Async streaming Ollama client.

Uses ``/api/chat`` with ``stream=true``. Yields incremental text deltas.
"""
from __future__ import annotations

import json
import logging
from typing import AsyncIterator

import httpx

log = logging.getLogger("llm.ollama")


class OllamaClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        keep_alive: str = "24h",
        num_ctx: int = 4096,
        timeout_s: float = 60.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.keep_alive = keep_alive
        self.num_ctx = num_ctx
        self._client = httpx.AsyncClient(timeout=timeout_s)

    async def prewarm(self) -> None:
        try:
            async for _ in self.chat_stream(
                [{"role": "user", "content": "ok"}], max_tokens=2, temperature=0
            ):
                pass
        except Exception as e:  # pragma: no cover
            log.warning("Ollama prewarm failed: %s", e)

    async def chat_stream(
        self,
        messages: list[dict],
        max_tokens: int = 120,
        temperature: float = 0.4,
        stop: list[str] | None = None,
        model: str | None = None,
    ) -> AsyncIterator[str]:
        payload = {
            "model": model or self.model,
            "messages": messages,
            "stream": True,
            "keep_alive": self.keep_alive,
            "options": {
                "num_ctx": self.num_ctx,
                "num_predict": max_tokens,
                "temperature": temperature,
                "stop": stop or [],
            },
        }
        url = f"{self.base_url}/api/chat"
        async with self._client.stream("POST", url, json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                msg = obj.get("message") or {}
                delta = msg.get("content") or ""
                if delta:
                    yield delta
                if obj.get("done"):
                    return

    async def classify(
        self, text: str, labels: list[str], system: str = "Classify the user message into exactly one label."
    ) -> str:
        """One-shot single-label classification using a tiny prompt. Greedy, max 6 tokens."""
        prompt = (
            f"{system}\nLabels: {', '.join(labels)}\n"
            f"User: {text}\nAnswer with one label only."
        )
        out: list[str] = []
        async for chunk in self.chat_stream(
            [{"role": "user", "content": prompt}], max_tokens=6, temperature=0
        ):
            out.append(chunk)
        ans = "".join(out).strip().lower()
        for lab in labels:
            if lab.lower() in ans:
                return lab
        return labels[-1]

    async def aclose(self) -> None:
        await self._client.aclose()
