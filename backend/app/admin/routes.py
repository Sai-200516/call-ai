"""Admin UI: KB ingest, scripts, examples, calls, leads, analytics.

Tiny FastAPI router with HTMX-rendered Jinja2 templates. HTTP Basic auth
gate. v0 is single-tenant.
"""
from __future__ import annotations

import asyncio
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.dialogue.manager import DialogueState
from app.rag import ingest as rag_ingest
from app.rag.retriever import HybridRetriever
from app.training import db, examples as fewshot_mod
from app.training.transcripts import supervisor_edit

router = APIRouter(prefix="/admin")
_security = HTTPBasic()
_templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

_retriever: HybridRetriever | None = None
_fewshots: fewshot_mod.FewShotBank | None = None


def _deps() -> tuple[HybridRetriever, fewshot_mod.FewShotBank]:
    global _retriever, _fewshots
    s = get_settings()
    if _retriever is None:
        _retriever = HybridRetriever(s.lance_dir, s.embed_model_path, s.rerank_model_path)
    if _fewshots is None:
        _fewshots = fewshot_mod.FewShotBank(_retriever.embedder)
    return _retriever, _fewshots


def _auth(creds: HTTPBasicCredentials = Depends(_security)) -> str:
    s = get_settings()
    ok_user = secrets.compare_digest(creds.username, s.admin_user)
    ok_pass = secrets.compare_digest(creds.password, s.admin_password.get_secret_value())
    if not (ok_user and ok_pass):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, headers={"WWW-Authenticate": "Basic"})
    return creds.username


@router.get("/", response_class=HTMLResponse)
async def home(request: Request, _: str = Depends(_auth)):
    retriever, _fb = _deps()
    return _templates.TemplateResponse("home.html", {
        "request": request,
        "kb_count": retriever.store.count(),
    })


# ---------- Knowledge Base ----------


@router.get("/kb", response_class=HTMLResponse)
async def kb_page(request: Request, _: str = Depends(_auth)):
    retriever, _fb = _deps()
    return _templates.TemplateResponse("kb.html", {
        "request": request, "count": retriever.store.count(),
    })


@router.post("/kb/upload")
async def kb_upload(file: UploadFile = File(...), language: str = Form(""), tags: str = Form(""), _: str = Depends(_auth)):
    retriever, _fb = _deps()
    inbox = Path("./data/training/inbox")
    inbox.mkdir(parents=True, exist_ok=True)
    dest = inbox / file.filename
    with dest.open("wb") as f:
        f.write(await file.read())
    n = await rag_ingest.ingest_path(retriever, dest, language=language, tags=tags)
    return RedirectResponse(url=f"/admin/kb?ingested={n}", status_code=303)


# ---------- Few-shot examples ----------


@router.get("/examples", response_class=HTMLResponse)
async def examples_page(request: Request, _: str = Depends(_auth)):
    with db.session_scope() as s:
        rows = s.query(db.FewShot).order_by(db.FewShot.id.desc()).limit(200).all()
        items = [{"id": r.id, "state": r.state, "q": r.customer_says, "a": r.ideal_reply, "w": r.weight} for r in rows]
    states = [s.value for s in DialogueState]
    return _templates.TemplateResponse("examples.html", {"request": request, "items": items, "states": states})


@router.post("/examples")
async def examples_add(state: str = Form(...), customer_says: str = Form(...), ideal_reply: str = Form(...), why: str = Form(""), _: str = Depends(_auth)):
    _retriever, fewshots = _deps()
    await fewshots.add(DialogueState(state), customer_says, ideal_reply, why)
    return RedirectResponse(url="/admin/examples", status_code=303)


# ---------- Calls / Outcomes ----------


@router.get("/calls", response_class=HTMLResponse)
async def calls_page(request: Request, _: str = Depends(_auth)):
    with db.session_scope() as s:
        rows = s.query(db.CallRecord).order_by(db.CallRecord.id.desc()).limit(100).all()
        items = [{
            "id": r.id, "started": r.started_at, "duration": r.duration_s,
            "language": r.language, "outcome": r.outcome, "summary": r.summary,
        } for r in rows]
    return _templates.TemplateResponse("calls.html", {"request": request, "items": items})


@router.get("/calls/{call_id}", response_class=HTMLResponse)
async def call_detail(call_id: int, request: Request, _: str = Depends(_auth)):
    with db.session_scope() as s:
        rec = s.get(db.CallRecord, call_id)
        if not rec:
            raise HTTPException(404)
        turns = sorted(rec.turns, key=lambda t: t.idx or 0)
        return _templates.TemplateResponse("call_detail.html", {"request": request, "call": rec, "turns": turns})


@router.post("/calls/{call_id}/edit/{turn_id}")
async def call_edit_turn(call_id: int, turn_id: int, edited_text: str = Form(...), _: str = Depends(_auth)):
    supervisor_edit(turn_id, edited_text)
    return RedirectResponse(url=f"/admin/calls/{call_id}", status_code=303)


# ---------- Leads ----------


@router.get("/leads", response_class=HTMLResponse)
async def leads_page(request: Request, _: str = Depends(_auth)):
    with db.session_scope() as s:
        rows = s.query(db.Lead).order_by(db.Lead.score.desc()).limit(200).all()
        items = [{"id": r.id, "name": r.masked_name, "phone": r.masked_phone, "tz": r.timezone,
                  "consent": r.consent_persist, "dnc": r.dnc, "score": r.score} for r in rows]
    return _templates.TemplateResponse("leads.html", {"request": request, "items": items})


# ---------- Analytics ----------


@router.get("/analytics", response_class=HTMLResponse)
async def analytics(request: Request, _: str = Depends(_auth)):
    from collections import Counter

    with db.session_scope() as s:
        outcomes = Counter([r.outcome or "unknown" for r in s.query(db.CallRecord).all()])
        variants = s.query(db.PromptVariant).all()
        v_rows = [{"slot": v.slot, "idx": v.variant_idx, "wins": v.wins, "losses": v.losses,
                   "rate": v.wins / max(v.wins + v.losses, 1)} for v in variants]
    return _templates.TemplateResponse("analytics.html", {"request": request, "outcomes": dict(outcomes), "variants": v_rows})
