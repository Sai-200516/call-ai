"""SQLAlchemy models + session for the encrypted SQLite store.

Uses SQLCipher when available (POSIX), falls back to plain SQLite on
Windows where pysqlcipher3 wheels are scarce. In production on Windows
prefer ``sqlite3-multiple-ciphers`` extension or move DB to WSL.
"""
from __future__ import annotations

import logging
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import keyring
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    event,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

log = logging.getLogger("training.db")

Base = declarative_base()


def _get_or_create_key(keyring_name: str) -> str:
    key = keyring.get_password("call-ai", keyring_name)
    if not key:
        import secrets

        key = secrets.token_urlsafe(48)
        keyring.set_password("call-ai", keyring_name, key)
    return key


def _build_engine(path: Path, keyring_name: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    use_cipher = sys.platform != "win32"
    if use_cipher:
        try:
            from pysqlcipher3 import dbapi2 as sqlcipher  # type: ignore

            url = f"sqlite+pysqlcipher://:x@/{path}?cipher=aes-256-cfb&kdf_iter=64000"
            engine = create_engine(url, module=sqlcipher, future=True)
            key = _get_or_create_key(keyring_name)

            @event.listens_for(engine, "connect")
            def _set_key(dbapi_conn, _):
                cur = dbapi_conn.cursor()
                cur.execute(f"PRAGMA key='{key}'")
                cur.close()

            return engine
        except Exception as e:  # pragma: no cover
            log.warning("SQLCipher unavailable (%s); using plain SQLite.", e)
    return create_engine(f"sqlite:///{path}", future=True)


_engine = None
_SessionLocal = None


def init(path: Path, keyring_name: str) -> None:
    global _engine, _SessionLocal
    _engine = _build_engine(path, keyring_name)
    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, future=True)
    Base.metadata.create_all(_engine)


@contextmanager
def session_scope():
    assert _SessionLocal is not None, "DB not initialized — call training.db.init() first"
    s = _SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


# ---------- Tables ----------


class Lead(Base):
    __tablename__ = "leads"
    id = Column(Integer, primary_key=True)
    masked_name = Column(String(64))
    masked_phone = Column(String(64))
    timezone = Column(String(64), default="UTC")
    consent_persist = Column(Boolean, default=False)
    dnc = Column(Boolean, default=False)
    score = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)
    calls = relationship("CallRecord", back_populates="lead")


class CallRecord(Base):
    __tablename__ = "calls"
    id = Column(Integer, primary_key=True)
    lead_id = Column(Integer, ForeignKey("leads.id"))
    started_at = Column(DateTime, default=datetime.utcnow)
    ended_at = Column(DateTime)
    duration_s = Column(Float, default=0.0)
    language = Column(String(8), default="")
    outcome = Column(String(32), default="")  # interested, callback, not_interested, dnc, meeting_booked, sale
    summary = Column(Text, default="")
    objections = Column(JSON, default=list)
    sentiment_trajectory = Column(JSON, default=list)
    talk_ratio = Column(Float, default=0.0)
    variant = Column(JSON, default=dict)  # {opener:0, pitch:1, ...}
    lead = relationship("Lead", back_populates="calls")
    turns = relationship("Turn", back_populates="call", cascade="all,delete-orphan")


class Turn(Base):
    __tablename__ = "turns"
    id = Column(Integer, primary_key=True)
    call_id = Column(Integer, ForeignKey("calls.id"))
    idx = Column(Integer)
    role = Column(String(16))  # user | assistant | filler | supervisor
    text = Column(Text)  # already PII-masked
    state = Column(String(16))
    intent = Column(String(32), default="")
    latency_ms = Column(Float, default=0.0)
    edited_text = Column(Text, default="")  # supervisor-edited "ideal" reply for LoRA dataset
    call = relationship("CallRecord", back_populates="turns")


class FewShot(Base):
    __tablename__ = "fewshots"
    id = Column(Integer, primary_key=True)
    state = Column(String(16))
    customer_says = Column(Text)
    ideal_reply = Column(Text)
    why = Column(Text, default="")
    weight = Column(Float, default=1.0)
    embedding = Column(JSON, default=list)


class PromptVariant(Base):
    __tablename__ = "variants"
    id = Column(Integer, primary_key=True)
    slot = Column(String(32))  # intro, pitch, objection, close, ...
    variant_idx = Column(Integer)
    wins = Column(Integer, default=1)   # Beta(α)
    losses = Column(Integer, default=1)  # Beta(β)
    last_used_at = Column(DateTime)


class AuditLog(Base):
    __tablename__ = "audit"
    id = Column(Integer, primary_key=True)
    ts = Column(DateTime, default=datetime.utcnow)
    actor = Column(String(64))
    action = Column(String(128))
    payload = Column(JSON, default=dict)
    prev_hash = Column(String(64), default="")
    this_hash = Column(String(64), default="")
