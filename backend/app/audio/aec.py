"""Acoustic Echo Cancellation hook (placeholder).

PJSIP on the Android side already runs WebRTC AEC, so by default this is
a pass-through. Provided so the orchestrator can call it uniformly and we
can swap in a real implementation (webrtc-audio-processing or speex) later.
"""
from __future__ import annotations


class PassThroughAEC:
    def process(self, mic_pcm: bytes, ref_pcm: bytes | None = None) -> bytes:  # noqa: D401
        return mic_pcm
