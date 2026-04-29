"""Encrypted, opt-in transcript persistence.

Stored text is ALREADY PII-masked by the orchestrator before being passed
to :func:`save_turn`. Raw audio is never persisted.
"""
from __future__ import annotations

from datetime import datetime

from app.training import db


def start_call(lead_id: int | None, language: str, variant: dict) -> int:
    with db.session_scope() as s:
        rec = db.CallRecord(
            lead_id=lead_id, started_at=datetime.utcnow(),
            language=language, variant=variant,
        )
        s.add(rec)
        s.flush()
        return int(rec.id)


def save_turn(call_id: int, idx: int, role: str, masked_text: str, state: str, intent: str = "", latency_ms: float = 0.0) -> None:
    with db.session_scope() as s:
        s.add(db.Turn(
            call_id=call_id, idx=idx, role=role, text=masked_text,
            state=state, intent=intent, latency_ms=latency_ms,
        ))


def end_call(call_id: int, *, outcome: str, summary: str, objections: list[str], talk_ratio: float, sentiment: list[float]) -> None:
    with db.session_scope() as s:
        rec = s.get(db.CallRecord, call_id)
        if not rec:
            return
        rec.ended_at = datetime.utcnow()
        if rec.started_at:
            rec.duration_s = (rec.ended_at - rec.started_at).total_seconds()
        rec.outcome = outcome
        rec.summary = summary
        rec.objections = objections
        rec.talk_ratio = talk_ratio
        rec.sentiment_trajectory = sentiment


def supervisor_edit(turn_id: int, edited_text: str) -> None:
    with db.session_scope() as s:
        t = s.get(db.Turn, turn_id)
        if t:
            t.edited_text = edited_text
