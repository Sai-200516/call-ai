"""WebSocket binary frame protocol.

A frame is::

    +------+--------+--------+----------------+
    | type | seq u32| ts u32 | payload (var)  |
    +------+--------+--------+----------------+
    | 1 B  |  4 B   |  4 B   |  N B           |

type:
  0x01 = inbound Opus audio (phone -> backend, 20 ms)
  0x02 = outbound Opus audio (backend -> phone, 20 ms)
  0x03 = inbound PCM16 16k mono 20 ms (uncompressed; for laptop demo or supervisor)
  0x04 = outbound PCM16 16k mono 20 ms
  0x10 = control JSON (UTF-8)
"""
from __future__ import annotations

import struct
from enum import IntEnum


class FrameType(IntEnum):
    AUDIO_IN_OPUS = 0x01
    AUDIO_OUT_OPUS = 0x02
    AUDIO_IN_PCM = 0x03
    AUDIO_OUT_PCM = 0x04
    CONTROL = 0x10


HEADER = struct.Struct("!BII")  # 1+4+4 = 9 bytes


def pack(frame_type: FrameType, seq: int, ts_ms: int, payload: bytes) -> bytes:
    return HEADER.pack(frame_type.value, seq & 0xFFFFFFFF, ts_ms & 0xFFFFFFFF) + payload


def unpack(buf: bytes) -> tuple[FrameType, int, int, bytes]:
    if len(buf) < HEADER.size:
        raise ValueError("short frame")
    t, seq, ts = HEADER.unpack_from(buf, 0)
    return FrameType(t), seq, ts, bytes(buf[HEADER.size:])
