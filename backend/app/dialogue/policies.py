"""Turn-taking & barge-in policies."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class TurnPolicy:
    # Time after we stop speaking before we treat new mic input as user turn.
    post_tts_gate_ms: int = 150
    # If LLM hasn't streamed first token within this, emit a filler.
    llm_stall_ms: int = 350
    # Hard ceiling per turn so a runaway model doesn't monologue.
    max_words_per_turn: int = 25
    # Words allowed to monologue without yielding to barge-in detection.
    barge_in_grace_ms: int = 80


# Cached short fillers for stall masking. Per-language list: text + voice file.
FILLERS = {
    "en": ["mm-hm.", "right.", "got it.", "okay."],
    "hi": ["हाँ.", "ठीक है.", "अच्छा."],
    "es": ["mm.", "claro.", "vale."],
    "default": ["mm-hm.", "right."],
}


def filler_for(language: str | None) -> str:
    code = (language or "en").split("-")[0].lower()
    pool = FILLERS.get(code) or FILLERS["default"]
    return pool[0]
