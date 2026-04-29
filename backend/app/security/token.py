"""HMAC handshake token for /ws/call.

The Android app and the backend share a 32+ byte secret. The app sends
``token = hex(HMAC_SHA256(secret, f"{device_id}|{ts}"))`` and the backend
verifies the timestamp is within 60 s.
"""
from __future__ import annotations

import hashlib
import hmac
import time


def make_token(secret: bytes, device_id: str) -> tuple[str, int]:
    ts = int(time.time())
    msg = f"{device_id}|{ts}".encode()
    sig = hmac.new(secret, msg, hashlib.sha256).hexdigest()
    return sig, ts


def verify_token(secret: bytes, device_id: str, ts: int, token: str, max_skew_s: int = 60) -> bool:
    if abs(int(time.time()) - int(ts)) > max_skew_s:
        return False
    msg = f"{device_id}|{ts}".encode()
    expected = hmac.new(secret, msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, token)
