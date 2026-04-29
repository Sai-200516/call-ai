"""Per-call orchestrator: VAD -> STT -> RAG -> LLM -> TTS, parallel & cancellable.

One ``CallSession`` is constructed per WebSocket. It owns:
  - `inbound`  : ringbuffer of raw 20 ms PCM16 frames from phone mic.
  - `outbound` : ringbuffer of 20 ms PCM16 frames bound for the phone speaker.
  - `interrupt`: asyncio.Event set on barge-in, used to cancel LLM+TTS.

Tasks:
  - `task_in`     : pulls inbound, runs VAD, feeds Whisper session, raises events.
  - `task_brain`  : on speech_end, runs intent -> RAG -> LLM stream -> TTS stream.
  - The supervisor socket can also push frames into `outbound` directly
    (push-to-talk) and set/clear `interrupt`.
"""
from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from typing import AsyncIterator

from app.audio.codec import (
    FRAME_SAMPLES,
    SAMPLE_RATE,
    OpusEncoderWrap,
    pcm16_to_float32,  # noqa: F401
)
from app.audio.ringbuffer import FrameRing
from app.audio.vad import SileroVAD, VadConfig, VadEvent
from app.dialogue import intents as intents_mod
from app.dialogue.manager import (
    CallContext,
    DialogueManager,
    DialogueState,
    Intent,
)
from app.dialogue.policies import TurnPolicy, filler_for
from app.llm.ollama_client import OllamaClient
from app.llm.prompts import MAX_TOKENS, render_system_prompt
from app.rag.retriever import HybridRetriever
from app.security.pii import mask
from app.stt.whisper_stream import WhisperEngine
from app.training import ab_bandit, transcripts
from app.tts.piper_stream import PiperEngine
from app.utils.timing import TurnLatency, now

log = logging.getLogger("orchestrator")

SLOTS = ["intro", "qualify", "pitch", "objection", "close", "wrap"]


@dataclass
class CallDeps:
    stt: WhisperEngine
    llm: OllamaClient
    tts: PiperEngine
    rag: HybridRetriever
    fewshots: object  # FewShotBank — typed loose to avoid circular import
    enabled_persist: bool = False
    lead_id: int | None = None


@dataclass
class CallSession:
    deps: CallDeps
    ctx: CallContext = field(default_factory=CallContext)
    inbound: FrameRing = field(default_factory=lambda: FrameRing(max_frames=200))
    outbound: FrameRing = field(default_factory=lambda: FrameRing(max_frames=200))
    interrupt: asyncio.Event = field(default_factory=asyncio.Event)
    vad: SileroVAD = field(default_factory=lambda: SileroVAD(cfg=VadConfig()))
    dialogue: DialogueManager | None = None
    speaking: bool = False  # True while we're emitting TTS
    call_id: int | None = None
    variant: dict[str, int] = field(default_factory=dict)
    policy: TurnPolicy = field(default_factory=TurnPolicy)
    encoder: OpusEncoderWrap = field(default_factory=OpusEncoderWrap)

    async def __aenter__(self):
        self.dialogue = DialogueManager(self.ctx)
        self.variant = ab_bandit.pick_variants(SLOTS, n_variants_per_slot=2)
        if self.deps.enabled_persist:
            try:
                self.call_id = transcripts.start_call(
                    self.deps.lead_id, language="", variant=self.variant
                )
            except Exception as e:  # pragma: no cover
                log.warning("transcripts.start_call failed: %s", e)
        return self

    async def __aexit__(self, exc_type, exc, tb):
        # Outcome handling delegated to the WS handler so it can write CRM after disconnect.
        return False

    # ----- task_in: ingest mic frames, drive VAD, feed STT -----
    async def task_in(self) -> AsyncIterator[dict]:
        session = self.deps.stt.session(language="auto")
        speech_end_t: float | None = None  # noqa: F841
        while True:
            frame = await self.inbound.pop(timeout=1.0)
            if frame is None:
                continue
            ev = self.vad.feed(frame)
            session.feed(frame)
            if ev == VadEvent.SPEECH_START:
                # If we are speaking, this is a barge-in.
                if self.speaking:
                    self.interrupt.set()
                    self.outbound.clear()
                    log.info("Barge-in detected; flushed outbound.")
                yield {"type": "speech_start", "t": now()}
            elif ev == VadEvent.SPEECH_END:
                t_end = now()
                # Finalize STT in background then yield
                tr = await session.finalize()
                if not tr.text.strip():
                    continue
                m = mask(tr.text)
                yield {
                    "type": "speech_end", "text": m.text,
                    "language": tr.language, "t_speech_end": t_end,
                }

    # ----- task_brain: per-utterance RAG+LLM+TTS -----
    async def respond(self, user_text: str, language: str | None, t_speech_end: float):
        assert self.dialogue is not None
        self.interrupt.clear()
        latency = TurnLatency(t_speech_end=t_speech_end)

        # Intent -> state
        intent = await intents_mod.classify(user_text, self.deps.llm)
        if intent == Intent.REMOVE_DNC and self.deps.lead_id:
            from app.security import consent

            consent.set_dnc(self.deps.lead_id)
        new_state = self.dialogue.step(intent)
        log.info("intent=%s -> state=%s", intent.value, new_state.value)

        # RAG (off-critical-path-ish; we await but it's fast)
        rag_hits = await self.deps.rag.retrieve(user_text, k=5, language=language or None)
        rag_text = "\n".join(f"- {h.text}" for h in rag_hits)

        # Few-shot examples
        fewshots = await self.deps.fewshots.top_k(new_state, user_text, k=3)
        fs_text = self.deps.fewshots.render(fewshots)

        # Pick variant idx for current state's slot
        slot = new_state.value
        v_idx = self.variant.get(slot, 0)

        sys_prompt = render_system_prompt(
            new_state, v_idx,
            company=self.ctx.company, agent_name=self.ctx.agent_name,
            persona=self.ctx.persona, pain_point=self.ctx.pain_point,
            product=self.ctx.product, proof=self.ctx.proof,
            headline_value=self.ctx.headline_value,
            rag_context=rag_text, examples=fs_text,
        )
        msgs = [{"role": "system", "content": sys_prompt}]
        # Recent conversation window (masked)
        for h in self.ctx.history[-8:]:
            msgs.append(h)
        msgs.append({"role": "user", "content": user_text})

        # Persist user turn (masked already)
        if self.call_id is not None:
            try:
                transcripts.save_turn(
                    self.call_id, self.ctx.turn_index, "user",
                    user_text, new_state.value, intent.value,
                )
            except Exception as e:  # pragma: no cover
                log.warning("save_turn user failed: %s", e)
        self.ctx.history.append({"role": "user", "content": user_text})
        self.ctx.turn_index += 1

        # Stream LLM -> sentence chunker -> TTS
        sentence_buf: list[str] = []
        first_token_t: float | None = None
        full_reply: list[str] = []
        max_tok = MAX_TOKENS.get(new_state, 80)

        async def speak_chunk(text: str):
            if not text.strip():
                return
            self.speaking = True
            try:
                async for pcm in self.deps.tts.synth_stream(text, language=language):
                    if self.interrupt.is_set():
                        return
                    self.outbound.push(pcm)
                    if latency.t_tts_first_byte == 0.0:
                        latency.t_tts_first_byte = now()
            finally:
                self.speaking = False

        # Stall watchdog: if no first token within policy.llm_stall_ms, emit filler.
        async def stall_filler():
            await asyncio.sleep(self.policy.llm_stall_ms / 1000.0)
            if first_token_t is None and not self.interrupt.is_set():
                await speak_chunk(filler_for(language))

        watchdog = asyncio.create_task(stall_filler())

        try:
            async for delta in self.deps.llm.chat_stream(
                msgs, max_tokens=max_tok, temperature=0.4,
                stop=["\nUser:", "\nCustomer:", "\n\n"],
            ):
                if self.interrupt.is_set():
                    break
                if first_token_t is None:
                    first_token_t = now()
                    latency.t_llm_first_tok = first_token_t
                    watchdog.cancel()
                full_reply.append(delta)
                sentence_buf.append(delta)
                joined = "".join(sentence_buf)
                # Emit on sentence boundary
                m = re.search(r"[\.\!\?][\s\)\]\"']?$", joined)
                if m or len(joined.split()) >= 12:
                    text = joined.strip()
                    sentence_buf.clear()
                    await speak_chunk(text)
            # Flush leftover
            tail = "".join(sentence_buf).strip()
            if tail and not self.interrupt.is_set():
                await speak_chunk(tail)
        finally:
            if not watchdog.done():
                watchdog.cancel()

        reply_text = mask("".join(full_reply)).text
        self.ctx.history.append({"role": "assistant", "content": reply_text})
        if self.call_id is not None:
            try:
                transcripts.save_turn(
                    self.call_id, self.ctx.turn_index, "assistant",
                    reply_text, new_state.value, "", latency_ms=latency.mouth_to_ear_ms(),
                )
            except Exception as e:  # pragma: no cover
                log.warning("save_turn assistant failed: %s", e)
        self.ctx.turn_index += 1
        log.info("turn p50 latency=%.1f ms", latency.mouth_to_ear_ms())

    async def run(self):
        async for ev in self.task_in():
            if ev["type"] == "speech_end":
                # Spawn brain as a task so we can interrupt it cleanly.
                brain = asyncio.create_task(
                    self.respond(ev["text"], ev.get("language"), ev["t_speech_end"])
                )
                # We don't await brain here; orchestrator continues to listen for barge-in.
                brain.add_done_callback(lambda t: t.exception() and log.exception(
                    "brain task error", exc_info=t.exception()))
