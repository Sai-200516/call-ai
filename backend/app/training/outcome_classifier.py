"""End-of-call outcome classifier (one-shot LLM JSON)."""
from __future__ import annotations

import json
import logging

from app.llm.ollama_client import OllamaClient

log = logging.getLogger("training.outcome")

_LABELS = ["interested", "callback", "not_interested", "dnc", "meeting_booked", "sale"]

_PROMPT = """You are a sales QA analyst. Given a call transcript, output ONLY a JSON object:
{
  "outcome": one of [%s],
  "sentiment": float in [-1, 1],
  "objections": [list of short labels],
  "next_action": short string,
  "summary": <= 60 words
}
Transcript:
%s
""" % ("|".join(_LABELS), "%s")


async def classify_call(llm: OllamaClient, transcript: str) -> dict:
    text: list[str] = []
    async for chunk in llm.chat_stream(
        [{"role": "user", "content": _PROMPT % transcript}],
        max_tokens=300, temperature=0,
    ):
        text.append(chunk)
    raw = "".join(text).strip()
    # Try to extract JSON
    try:
        start = raw.index("{")
        end = raw.rindex("}") + 1
        data = json.loads(raw[start:end])
    except Exception as e:
        log.warning("Outcome classifier returned non-JSON (%s); raw=%r", e, raw[:200])
        return {"outcome": "not_interested", "sentiment": 0.0, "objections": [], "next_action": "", "summary": ""}
    if data.get("outcome") not in _LABELS:
        data["outcome"] = "not_interested"
    return data
