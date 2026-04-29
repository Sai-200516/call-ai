"""/ws/call : phone <-> backend audio channel.

Connection lifecycle:
1. Client opens ws with ``?device_id=...&ts=...&token=...``.
2. Backend verifies HMAC.
3. Backend constructs a CallSession and starts the orchestrator + a sender task.
4. Each binary frame is decoded; audio frames push into the inbound ringbuffer.
5. Sender task pulls outbound frames, Opus-encodes (if requested), and ships.
6. On disconnect we run end-of-call: outcome classify, CRM push, bandit update.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.audio.codec import FRAME_SAMPLES, OpusDecoderWrap
from app.config import get_settings
from app.crm.base import CallOutcomePayload, get_sink
from app.dialogue.manager import CallContext
from app.pipeline.orchestrator import CallDeps, CallSession, SLOTS
from app.rag.retriever import HybridRetriever
from app.security.token import verify_token
from app.training import ab_bandit, examples as fewshot_mod, transcripts
from app.training.outcome_classifier import classify_call
from app.ws.framing import FrameType, pack, unpack
from app.ws.supervisor_socket import set_active_call, clear_active_call

log = logging.getLogger("ws.call")
router = APIRouter()

# Singleton retriever + few-shot bank (cheap to share — read-mostly).
_retriever: HybridRetriever | None = None
_fewshots: fewshot_mod.FewShotBank | None = None


def _get_singletons() -> tuple[HybridRetriever, fewshot_mod.FewShotBank]:
    global _retriever, _fewshots
    s = get_settings()
    if _retriever is None:
        _retriever = HybridRetriever(
            lance_dir=s.lance_dir,
            embed_model=s.embed_model_path,
            rerank_model=s.rerank_model_path,
        )
    if _fewshots is None:
        _fewshots = fewshot_mod.FewShotBank(_retriever.embedder)
    return _retriever, _fewshots


@router.websocket("/ws/call")
async def call_socket(
    ws: WebSocket,
    device_id: str = Query(...),
    ts: int = Query(...),
    token: str = Query(...),
    lead_id: int | None = Query(default=None),
):
    settings = get_settings()
    secret = settings.ws_hmac_secret.get_secret_value().encode()
    if not verify_token(secret, device_id, ts, token):
        await ws.close(code=4401)
        return

    await ws.accept()
    log.info("call ws accepted device=%s lead=%s", device_id, lead_id)

    retriever, fewshots = _get_singletons()
    deps = CallDeps(
        stt=ws.app.state.stt, llm=ws.app.state.llm, tts=ws.app.state.tts,
        rag=retriever, fewshots=fewshots,
        enabled_persist=settings.default_consent, lead_id=lead_id,
    )
    decoder = OpusDecoderWrap()
    seq_out = 0

    async with CallSession(deps=deps, ctx=CallContext()) as call:
        set_active_call(call)
        # Sender: drain outbound ringbuffer to the websocket.
        async def sender():
            nonlocal seq_out
            while True:
                frame = await call.outbound.pop(timeout=1.0)
                if frame is None:
                    if ws.client_state.value != 1:  # not CONNECTED
                        return
                    continue
                # Frame is PCM16 @16k 20ms (320 samples = 640 bytes)
                msg = pack(FrameType.AUDIO_OUT_PCM, seq_out, int(time.monotonic() * 1000), frame)
                seq_out = (seq_out + 1) & 0xFFFFFFFF
                try:
                    await ws.send_bytes(msg)
                except Exception:
                    return

        send_task = asyncio.create_task(sender())
        run_task = asyncio.create_task(call.run())

        try:
            while True:
                msg = await ws.receive()
                if "bytes" in msg and msg["bytes"] is not None:
                    try:
                        ftype, _seq, _ts, payload = unpack(msg["bytes"])
                    except Exception:
                        continue
                    if ftype == FrameType.AUDIO_IN_OPUS:
                        try:
                            pcm = decoder.decode_to_pcm16(payload)
                        except Exception:
                            continue
                        call.inbound.push(pcm)
                    elif ftype == FrameType.AUDIO_IN_PCM:
                        # Already PCM16 16k 20ms
                        if len(payload) == FRAME_SAMPLES * 2:
                            call.inbound.push(payload)
                    elif ftype == FrameType.CONTROL:
                        try:
                            ctrl = json.loads(payload.decode("utf-8"))
                        except Exception:
                            continue
                        await _handle_control(ctrl, call)
                elif "text" in msg and msg["text"] is not None:
                    try:
                        ctrl = json.loads(msg["text"])
                        await _handle_control(ctrl, call)
                    except Exception:
                        pass
        except WebSocketDisconnect:
            log.info("call ws disconnected")
        finally:
            run_task.cancel()
            send_task.cancel()
            await asyncio.gather(run_task, send_task, return_exceptions=True)
            await _end_call(call, settings)
            clear_active_call()


async def _handle_control(ctrl: dict, call: CallSession) -> None:
    kind = ctrl.get("type")
    if kind == "barge_in":
        call.interrupt.set()
        call.outbound.clear()
    elif kind == "consent":
        call.deps.enabled_persist = bool(ctrl.get("granted"))
    elif kind == "set_context":
        # Allow runtime update of pitch context (company, persona, etc.)
        for k, v in ctrl.items():
            if hasattr(call.ctx, k) and isinstance(v, (str, int, float, bool)):
                setattr(call.ctx, k, v)


async def _end_call(call: CallSession, settings) -> None:
    if call.call_id is None:
        # Still update bandit pessimistically as 'no_outcome' (treated as loss).
        ab_bandit.update(call.variant, outcome="no_outcome")
        return
    # Build a transcript string from masked history.
    transcript = "\n".join(f"{h['role']}: {h['content']}" for h in call.ctx.history[-30:])
    try:
        result = await classify_call(call.deps.llm, transcript)
    except Exception as e:
        log.warning("outcome classify failed: %s", e)
        result = {"outcome": "not_interested", "summary": "", "objections": [], "next_action": "", "sentiment": 0.0}

    transcripts.end_call(
        call.call_id,
        outcome=result["outcome"],
        summary=result.get("summary", ""),
        objections=result.get("objections", []),
        talk_ratio=0.5,
        sentiment=[float(result.get("sentiment", 0.0))],
    )
    ab_bandit.update(call.variant, outcome=result["outcome"])

    sink = get_sink(settings.crm_backend)
    if sink is not None:
        try:
            await sink.push_outcome(CallOutcomePayload(
                contact_name=call.ctx.persona,
                contact_phone="",
                outcome=result["outcome"],
                summary=result.get("summary", ""),
                next_action=result.get("next_action", ""),
                duration_s=0.0,
                language="",
            ))
        except Exception as e:
            log.warning("CRM push failed: %s", e)
