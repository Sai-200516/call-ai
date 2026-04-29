"""Language detection helper. Whisper does this internally but we expose
an explicit detect on a 1-second window so the UI can lock the voice."""
from __future__ import annotations

import asyncio

import numpy as np

from app.audio.codec import SAMPLE_RATE, pcm16_to_float32
from app.stt.whisper_stream import WhisperEngine


async def detect(engine: WhisperEngine, pcm16: bytes) -> str | None:
    if len(pcm16) < SAMPLE_RATE * 2:
        return None
    audio = pcm16_to_float32(pcm16[: SAMPLE_RATE * 2])
    await engine._ensure_loaded()
    _, lang = await asyncio.to_thread(engine._decode, audio, None, True)
    return lang
