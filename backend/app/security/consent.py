"""Consent + DNC management."""
from __future__ import annotations

from app.training import db


def is_dnc(lead_id: int) -> bool:
    with db.session_scope() as s:
        lead = s.get(db.Lead, lead_id)
        return bool(lead and lead.dnc)


def set_dnc(lead_id: int) -> None:
    with db.session_scope() as s:
        lead = s.get(db.Lead, lead_id)
        if lead:
            lead.dnc = True
            lead.consent_persist = False  # implicit revoke


def set_consent(lead_id: int, value: bool) -> None:
    with db.session_scope() as s:
        lead = s.get(db.Lead, lead_id)
        if lead:
            lead.consent_persist = value


def wipe_lead(lead_id: int) -> int:
    """Delete all turns and call records for a lead. Returns rows wiped."""
    with db.session_scope() as s:
        wiped = 0
        calls = s.query(db.CallRecord).filter_by(lead_id=lead_id).all()
        for c in calls:
            wiped += s.query(db.Turn).filter_by(call_id=c.id).delete()
            s.delete(c)
        return wiped
