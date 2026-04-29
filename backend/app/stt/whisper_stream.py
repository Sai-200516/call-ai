"""Streaming faster-whisper engine.

One model loaded into VRAM (int8_float16 on CUDA). Each call gets a
``WhisperSession`` that owns a sliding PCM buffer and produces partial +
final transcripts. Decoding runs in a thread to keep the event loop free.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import AsyncIterator

import numpy as np

from app.audio.codec import SAMPLE_RATE, pcm16_to_float32

log = logging.getLogger("stt.whisper")


@dataclass
class Transcript:
    text: str
    is_final: bool
    language: str | None = None


class WhisperEngine:
    def __init__(self, model: str, device: str = "cuda", compute_type: str = "int8_float16") -> None:
        self.model_name = model
        self.device = device
        self.compute_type = compute_type
        self._model = None
        self._lock = asyncio.Lock()

    async def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        async with self._lock:
            if self._model is not None:
                return
            from faster_whisper import WhisperModel

            log.info("Loading Whisper model=%s device=%s compute=%s",
                     self.model_name, self.device, self.compute_type)
            try:
                self._model = WhisperModel(
                    self.model_name, device=self.device, compute_type=self.compute_type
                )
            except Exception as e:
                log.warning("Whisper GPU load failed (%s); falling back to CPU int8.", e)
                self._model = WhisperModel(self.model_name, device="cpu", compute_type="int8")

    async def prewarm(self) -> None:
        await self._ensure_loaded()
        # one tiny dummy decode
        zeros = np.zeros(SAMPLE_RATE, dtype=np.float32)
        await asyncio.to_thread(self._decode, zeros, "en", False)

    def _decode(self, audio: np.ndarray, language: str | None, partial: bool) -> tuple[str, str | None]:
        assert self._model is not None
        beam = 1 if partial else 1
        segs, info = self._model.transcribe(
            audio,
            language=None if language in (None, "auto") else language,
            beam_size=beam,
            vad_filter=False,
            condition_on_previous_text=False,
            without_timestamps=True,
        )
        text = "".join(seg.text for seg in segs).strip()
        return text, getattr(info, "language", None)

    def session(self, language: str = "auto") -> "WhisperSession":
        return WhisperSession(self, language)

    async def aclose(self) -> None:  # pragma: no cover
        self._model = None


class WhisperSession:
    """Per-call streaming session.

    Feed PCM16 bytes via :meth:`feed`. Call :meth:`partial` periodically while
    the user is speaking, :meth:`finalize` after VAD speech_end.
    """

    PARTIAL_WINDOW_S = 5.0  # max seconds of audio considered for a partial
    MAX_BUFFER_S = 12.0

    def __init__(self, engine: WhisperEngine, language: str) -> None:
        self._engine = engine
        self._lang_lock: str | None = None if language == "auto" else language
        self._buf = np.zeros(0, dtype=np.float32)
        self._partial_text = ""

    def feed(self, pcm16: bytes) -> None:
        if not pcm16:
            return
        self._buf = np.concatenate((self._buf, pcm16_to_float32(pcm16)))
        # Cap the buffer
        max_samples = int(self.MAX_BUFFER_S * SAMPLE_RATE)
        if self._buf.size > max_samples:
            self._buf = self._buf[-max_samples:]

    async def partial(self) -> Transcript | None:
        if self._buf.size < SAMPLE_RATE // 2:  # <0.5s of audio
            return None
        await self._engine._ensure_loaded()
        win = self._buf[-int(self.PARTIAL_WINDOW_S * SAMPLE_RATE):]
        text, lang = await asyncio.to_thread(self._engine._decode, win, self._lang_lock, True)
        if lang and not self._lang_lock:
            self._lang_lock = lang
        if text and text != self._partial_text:
            self._partial_text = text
        return Transcript(text=text, is_final=False, language=self._lang_lock)

    async def finalize(self) -> Transcript:
        await self._engine._ensure_loaded()
        if self._buf.size == 0:
            return Transcript(text="", is_final=True, language=self._lang_lock)
        text, lang = await asyncio.to_thread(self._engine._decode, self._buf, self._lang_lock, False)
        if lang and not self._lang_lock:
            self._lang_lock = lang
        # Reset for next utterance
        self._buf = np.zeros(0, dtype=np.float32)
        self._partial_text = ""
        return Transcript(text=text, is_final=True, language=self._lang_lock)

    @property
    def language(self) -> str | None:
        return self._lang_lock

    async def stream_partials(self, period_s: float = 0.25) -> AsyncIterator[Transcript]:
        """Optional: yield partials at fixed cadence."""
        while True:
            await asyncio.sleep(period_s)
            t = await self.partial()
            if t is not None:
                yield t
