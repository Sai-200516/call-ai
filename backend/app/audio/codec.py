"""Opus codec + resampling helpers.

Wire format: 20 ms Opus frames, 16 kHz mono. Decoder accepts any standard
Opus rate; we resample on the fly with ``soxr`` if needed.
"""
from __future__ import annotations

import logging

import numpy as np

try:
    import opuslib  # type: ignore
except ImportError:  # PCM-only dev path (e.g. Windows without libopus)
    opuslib = None  # type: ignore[assignment]

import soxr

SAMPLE_RATE = 16_000
FRAME_MS = 20
FRAME_SAMPLES = SAMPLE_RATE * FRAME_MS // 1000  # 320 samples
CHANNELS = 1

log = logging.getLogger("audio.codec")


class OpusEncoderWrap:
    """20 ms frame Opus encoder. Reuse one instance per stream."""

    def __init__(self, sample_rate: int = SAMPLE_RATE, bitrate: int = 24_000) -> None:
        if opuslib is None:
            raise RuntimeError("opuslib not installed; build with libopus or use PCM frame type")
        self._enc = opuslib.Encoder(sample_rate, CHANNELS, opuslib.APPLICATION_VOIP)
        self._enc.bitrate = bitrate
        self._sr = sample_rate

    def encode_pcm16(self, pcm: bytes) -> bytes:
        # pcm must be exactly FRAME_SAMPLES * 2 bytes (mono int16).
        return self._enc.encode(pcm, FRAME_SAMPLES)


class OpusDecoderWrap:
    def __init__(self, sample_rate: int = SAMPLE_RATE) -> None:
        if opuslib is None:
            raise RuntimeError("opuslib not installed; build with libopus or use PCM frame type")
        self._dec = opuslib.Decoder(sample_rate, CHANNELS)
        self._sr = sample_rate

    def decode_to_pcm16(self, packet: bytes) -> bytes:
        return self._dec.decode(packet, FRAME_SAMPLES)


def resample_pcm16(pcm: bytes, src_sr: int, dst_sr: int) -> bytes:
    if src_sr == dst_sr:
        return pcm
    arr = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    out = soxr.resample(arr, src_sr, dst_sr, quality="QQ")  # quick quality, lowest latency
    out_i16 = np.clip(out * 32768.0, -32768, 32767).astype(np.int16)
    return out_i16.tobytes()


def pcm16_to_float32(pcm: bytes) -> np.ndarray:
    return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
