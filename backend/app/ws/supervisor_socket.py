"""/ws/supervisor : laptop operator channel.

Receives:
  - control JSON: {type: barge_in|push_to_talk|mute_ai|hangup|force_state, ...}
  - PCM16 16k mono 20 ms frames when push_to_talk is on.

Routes operator audio straight into the active call's outbound ringbuffer
(so the prospect hears the human), and sets/clears the AI interrupt.
"""
from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.ws.framing import FrameType, unpack

log = logging.getLogger("ws.supervisor")
router = APIRouter()

# In-process pointer to the *current* CallSession. v0 single-call assumption.
# The call_socket sets this when a call starts.
_active_call: dict = {"session": None}


def set_active_call(session) -> None:
    _active_call["session"] = session


def clear_active_call() -> None:
    _active_call["session"] = None


@router.websocket("/ws/supervisor")
async def supervisor_socket(ws: WebSocket):
    await ws.accept()
    log.info("supervisor connected")
    try:
        while True:
            msg = await ws.receive()
            session = _active_call.get("session")
            if "bytes" in msg and msg["bytes"] is not None and session is not None:
                try:
                    ftype, _seq, _ts, payload = unpack(msg["bytes"])
                except Exception:
                    continue
                if ftype in (FrameType.AUDIO_IN_PCM, FrameType.AUDIO_OUT_PCM):
                    # Operator voice -> outbound to phone, and mute AI.
                    session.interrupt.set()
                    session.outbound.push(payload)
            elif "text" in msg and msg["text"] is not None:
                try:
                    ctrl = json.loads(msg["text"])
                except Exception:
                    continue
                if session is None:
                    continue
                kind = ctrl.get("type")
                if kind == "barge_in":
                    session.interrupt.set(); session.outbound.clear()
                elif kind == "mute_ai":
                    session.interrupt.set(); session.outbound.clear()
                elif kind == "push_to_talk_on":
                    session.interrupt.set(); session.outbound.clear()
                elif kind == "push_to_talk_off":
                    session.interrupt.clear()
                elif kind == "hangup":
                    await ws.close()
                    return
                elif kind == "force_state":
                    from app.dialogue.manager import DialogueState

                    try:
                        session.dialogue.state = DialogueState(ctrl["state"])
                    except Exception:
                        pass
    except WebSocketDisconnect:
        log.info("supervisor disconnected")
