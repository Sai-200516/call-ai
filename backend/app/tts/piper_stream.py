"""Streaming Piper TTS via subprocess.

We spawn ``piper --model <voice>.onnx --output-raw`` per utterance, write
sentence chunks to stdin, and stream raw 22.05 kHz PCM16 from stdout. The
orchestrator resamples to 16 kHz and Opus-encodes per 20 ms frame.

Why subprocess? Piper's Python binding (``piper-tts``) is fine for batch
but the CLI's raw-output mode is the lowest-latency public path on Windows.
"""
from __future__ import annotations

import asyncio
import logging
import shutil
from pathlib import Path
from typing import AsyncIterator

from app.audio.codec import SAMPLE_RATE, resample_pcm16
from app.tts.voice_router import voice_for

log = logging.getLogger("tts.piper")

PIPER_NATIVE_SR = 22_050
READ_CHUNK = 4096  # bytes from piper stdout


class PiperEngine:
    def __init__(self, binary: str, voices_dir: Path, default_voice: str) -> None:
        self.binary = binary
        self.voices_dir = Path(voices_dir)
        self.default_voice = default_voice

    async def prewarm(self) -> None:
        # Verify binary exists; do not synthesize during prewarm to avoid spawning subprocess on every start.
        if shutil.which(self.binary) is None:
            log.warning("Piper binary not found in PATH (%s). TTS will fail until installed.", self.binary)

    def _voice_path(self, language: str | None) -> Path:
        v = voice_for(language, self.voices_dir, self.default_voice)
        return self.voices_dir / f"{v}.onnx"

    async def synth_stream(
        self, text: str, language: str | None = None, target_sr: int = SAMPLE_RATE
    ) -> AsyncIterator[bytes]:
        """Yield 20 ms PCM16 frames at ``target_sr`` for the given text."""
        voice_path = self._voice_path(language)
        if not voice_path.exists():
            log.error("Voice file missing: %s", voice_path)
            return
        cmd = [self.binary, "--model", str(voice_path), "--output-raw", "--quiet"]
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        assert proc.stdin and proc.stdout
        # Single utterance per process: write text then close stdin.
        proc.stdin.write((text.strip() + "\n").encode("utf-8"))
        await proc.stdin.drain()
        proc.stdin.close()

        leftover = b""
        frame_bytes_at_target_sr = (target_sr * 20 // 1000) * 2  # 20 ms PCM16
        try:
            while True:
                chunk = await proc.stdout.read(READ_CHUNK)
                if not chunk:
                    break
                # Resample chunk-by-chunk; tiny quality cost for big latency win.
                resampled = resample_pcm16(chunk, PIPER_NATIVE_SR, target_sr)
                buf = leftover + resampled
                # Slice into 20 ms frames
                while len(buf) >= frame_bytes_at_target_sr:
                    yield buf[:frame_bytes_at_target_sr]
                    buf = buf[frame_bytes_at_target_sr:]
                leftover = buf
            if leftover:
                # Pad final partial frame with silence.
                pad = b"\x00" * (frame_bytes_at_target_sr - len(leftover))
                yield leftover + pad
        finally:
            try:
                proc.terminate()
            except ProcessLookupError:
                pass
            await proc.wait()

    async def aclose(self) -> None:  # pragma: no cover
        pass
