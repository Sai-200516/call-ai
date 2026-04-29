"""Silero VAD v5 wrapper (ONNX, CPU).

Emits ``speech_start`` / ``speech_end`` events given 20 ms PCM frames.
Implements minimum-speech and hangover gates.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum

import numpy as np

from app.audio.codec import FRAME_SAMPLES, SAMPLE_RATE, pcm16_to_float32

log = logging.getLogger("audio.vad")


class VadEvent(Enum):
    NONE = 0
    SPEECH_START = 1
    SPEECH_END = 2


@dataclass
class VadConfig:
    threshold: float = 0.5
    min_speech_ms: int = 120
    hangover_ms: int = 250


class SileroVAD:
    """Silero VAD v5. Loads onnxruntime model at construction."""

    def __init__(self, model_path: str | None = None, cfg: VadConfig | None = None) -> None:
        self.cfg = cfg or VadConfig()
        try:
            import onnxruntime as ort  # noqa: F401
            from silero_vad import load_silero_vad  # type: ignore

            self._model = load_silero_vad(onnx=True)
            self._has_real = True
        except Exception as e:  # pragma: no cover - keeps test envs working
            log.warning("Silero VAD not available (%s) — falling back to energy VAD.", e)
            self._has_real = False

        self._in_speech = False
        self._speech_ms = 0
        self._silence_ms = 0
        # Silero expects 512-sample windows at 16k.
        self._buf = np.zeros(0, dtype=np.float32)

    def _is_speech_window(self, win: np.ndarray) -> bool:
        if self._has_real:
            import torch

            t = torch.from_numpy(win)
            with torch.no_grad():
                p = self._model(t, SAMPLE_RATE).item()
            return p >= self.cfg.threshold
        # Fallback: simple RMS gate.
        rms = float(np.sqrt(np.mean(win * win) + 1e-9))
        return rms > 0.012

    def feed(self, pcm_frame: bytes) -> VadEvent:
        """Feed one 20 ms (320 samples) PCM16 frame; returns at most one event."""
        if len(pcm_frame) != FRAME_SAMPLES * 2:
            return VadEvent.NONE
        f = pcm16_to_float32(pcm_frame)
        self._buf = np.concatenate((self._buf, f))
        event = VadEvent.NONE
        # Process in 512-sample windows (~32 ms) — Silero v5 expects this.
        while self._buf.size >= 512:
            win = self._buf[:512]
            self._buf = self._buf[512:]
            speech = self._is_speech_window(win)
            window_ms = 32
            if speech:
                self._speech_ms += window_ms
                self._silence_ms = 0
                if not self._in_speech and self._speech_ms >= self.cfg.min_speech_ms:
                    self._in_speech = True
                    event = VadEvent.SPEECH_START
            else:
                self._silence_ms += window_ms
                if self._in_speech and self._silence_ms >= self.cfg.hangover_ms:
                    self._in_speech = False
                    self._speech_ms = 0
                    event = VadEvent.SPEECH_END
        return event

    @property
    def in_speech(self) -> bool:
        return self._in_speech

    def reset(self) -> None:
        self._in_speech = False
        self._speech_ms = 0
        self._silence_ms = 0
        self._buf = np.zeros(0, dtype=np.float32)
