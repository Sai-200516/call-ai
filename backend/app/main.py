"""FastAPI entrypoint.

Real-time call-AI backend.

Run:  uvicorn app.main:app --host 127.0.0.1 --port 8765
"""
from __future__ import annotations

import asyncio
import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.admin.routes import router as admin_router
from app.config import get_settings
from app.llm.ollama_client import OllamaClient
from app.stt.whisper_stream import WhisperEngine
from app.tts.piper_stream import PiperEngine
from app.utils.nolog import install_nolog
from app.ws.call_socket import router as call_router
from app.ws.supervisor_socket import router as supervisor_router

log = logging.getLogger("call-ai")


def _install_event_loop() -> None:
    try:
        if sys.platform == "win32":
            import winloop  # type: ignore

            winloop.install()
        else:
            import uvloop  # type: ignore

            uvloop.install()
    except Exception:  # pragma: no cover - best effort
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    install_nolog()
    _install_event_loop()
    settings = get_settings()
    log.info("Starting call-ai backend on %s:%d", settings.host, settings.port)

    # Initialize encrypted DB.
    from app.training import db as _db

    _db.init(settings.sqlite_path, settings.sqlite_key_keyring_name)

    # Pre-warm engines (single-process, single-call assumption for v0).
    app.state.stt = WhisperEngine(
        model=settings.whisper_model,
        device=settings.whisper_device,
        compute_type=settings.whisper_compute,
    )
    app.state.tts = PiperEngine(
        binary=settings.piper_bin,
        voices_dir=settings.piper_voices_dir,
        default_voice=settings.piper_default_voice,
    )
    app.state.llm = OllamaClient(
        base_url=settings.ollama_url,
        model=settings.ollama_model,
        keep_alive=settings.ollama_keep_alive,
        num_ctx=settings.ollama_num_ctx,
    )

    # Background pre-warm: run one tiny inference of each engine concurrently.
    async def _prewarm() -> None:
        try:
            await asyncio.gather(
                app.state.stt.prewarm(),
                app.state.tts.prewarm(),
                app.state.llm.prewarm(),
                return_exceptions=True,
            )
            log.info("Engines pre-warmed.")
        except Exception as e:  # pragma: no cover
            log.warning("Pre-warm failed: %s", e)

    asyncio.create_task(_prewarm())
    try:
        yield
    finally:
        await app.state.llm.aclose()
        await app.state.tts.aclose()
        await app.state.stt.aclose()


app = FastAPI(title="call-ai backend", version="0.1.0", lifespan=lifespan)
app.include_router(call_router)
app.include_router(supervisor_router)
app.include_router(admin_router)

# Static for admin UI
import os
_static = os.path.join(os.path.dirname(__file__), "admin", "static")
if os.path.isdir(_static):
    app.mount("/static", StaticFiles(directory=_static), name="static")


@app.get("/healthz")
async def healthz() -> dict:
    return {"ok": True, "version": "0.1.0"}
