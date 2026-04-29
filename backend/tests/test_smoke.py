"""Smoke tests that don't need GPUs / models / Ollama.

Run: pytest backend/tests
"""
from __future__ import annotations

import asyncio

import pytest

from app.audio.codec import FRAME_SAMPLES
from app.audio.ringbuffer import FrameRing
from app.dialogue.intents import classify
from app.dialogue.manager import CallContext, DialogueManager, DialogueState, Intent
from app.security.pii import mask
from app.security.token import make_token, verify_token


def test_dialogue_fsm_transitions():
    ctx = CallContext()
    fsm = DialogueManager(ctx)
    assert fsm.state == DialogueState.INTRO
    fsm.step(Intent.GREET)
    assert fsm.state == DialogueState.QUALIFY
    fsm.step(Intent.OBJECTION_PRICE)
    assert fsm.state == DialogueState.OBJECTION
    fsm.step(Intent.INTERESTED)
    assert fsm.state == DialogueState.CLOSE
    fsm.step(Intent.BOOK_MEETING)
    assert fsm.state == DialogueState.WRAP


def test_objection_cap_forces_wrap():
    ctx = CallContext()
    fsm = DialogueManager(ctx)
    fsm.state = DialogueState.QUALIFY
    fsm.step(Intent.OBJECTION_PRICE)
    fsm.step(Intent.OBJECTION_TIMING)
    fsm.step(Intent.OBJECTION_TRUST)
    assert fsm.state == DialogueState.WRAP


@pytest.mark.asyncio
async def test_intent_regex_matches():
    assert (await classify("not interested, thanks")) == Intent.NOT_INTERESTED
    assert (await classify("how much does it cost?")) == Intent.OBJECTION_PRICE
    assert (await classify("please remove me from your list")) == Intent.REMOVE_DNC


def test_pii_masks_phone_email():
    r = mask("Call me at +1 (415) 555-1234 or jane@acme.com")
    assert "[PHONE_" in r.text
    assert "[EMAIL_" in r.text


def test_token_roundtrip():
    secret = b"a" * 32
    sig, ts = make_token(secret, "dev42")
    assert verify_token(secret, "dev42", ts, sig)
    assert not verify_token(secret, "dev42", ts, "bad")


@pytest.mark.asyncio
async def test_ringbuffer_drop_oldest():
    rb = FrameRing(max_frames=3)
    for i in range(5):
        rb.push(bytes([i]) * (FRAME_SAMPLES * 2))
    out = []
    for _ in range(3):
        out.append(await rb.pop(timeout=0.1))
    # Should be the last 3 (2,3,4)
    assert out[0][0] == 2 and out[1][0] == 3 and out[2][0] == 4
