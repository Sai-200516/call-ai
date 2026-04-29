"""High-resolution timing helpers (monotonic, wall-clock-free)."""
from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass, field

import logging

log = logging.getLogger("timing")


@dataclass
class TurnLatency:
    t_speech_end: float = 0.0
    t_stt_final: float = 0.0
    t_llm_first_tok: float = 0.0
    t_tts_first_byte: float = 0.0
    extras: dict[str, float] = field(default_factory=dict)

    def mouth_to_ear_ms(self) -> float:
        if not (self.t_speech_end and self.t_tts_first_byte):
            return 0.0
        return (self.t_tts_first_byte - self.t_speech_end) * 1000.0


def now() -> float:
    return time.perf_counter()


@contextmanager
def timed(label: str):
    t0 = now()
    try:
        yield
    finally:
        log.info("%s took %.1f ms", label, (now() - t0) * 1000.0)
