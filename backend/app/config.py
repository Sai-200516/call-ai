"""Centralized settings (pydantic-settings).

Loads from environment / .env. Do NOT log values from this object directly;
secrets are masked by ``__repr__`` overrides where applicable.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Network
    host: str = "127.0.0.1"
    port: int = 8765
    ws_hmac_secret: SecretStr = Field(default=SecretStr("change-me"))

    # Ollama
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:3b-instruct-q4_K_M"
    ollama_keep_alive: str = "24h"
    ollama_num_ctx: int = 4096

    # Whisper
    whisper_model: str = "small"
    whisper_device: str = "cuda"
    whisper_compute: str = "int8_float16"
    whisper_lang: str = "auto"

    # Piper
    piper_bin: str = "piper"
    piper_voices_dir: Path = Path("./data/models/piper")
    piper_default_voice: str = "en_US-amy-medium"

    # VAD
    vad_aggressiveness: int = 2
    vad_hangover_ms: int = 250
    vad_min_speech_ms: int = 120

    # RAG
    lance_dir: Path = Path("./data/lance")
    embed_model_path: Path = Path("./data/models/bge-m3-onnx")
    rerank_model_path: Path = Path("./data/models/bge-reranker-v2-m3-onnx")
    rag_top_k: int = 5

    # Storage
    sqlite_path: Path = Path("./data/sqlite/app.db")
    sqlite_key_keyring_name: str = "call-ai-db"

    # Privacy
    pii_mask: bool = True
    default_consent: bool = False
    transcript_retention_days: int = 90

    # Admin
    admin_user: str = "admin"
    admin_password: SecretStr = Field(default=SecretStr("change-me"))

    # CRM
    crm_backend: str = "none"  # none | gsheets | hubspot | zoho
    hubspot_token: SecretStr = Field(default=SecretStr(""))
    zoho_token: SecretStr = Field(default=SecretStr(""))
    gsheets_spreadsheet_id: str = ""
    gsheets_sa_json: str = ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    s = Settings()
    # Ensure data dirs exist
    for p in (s.lance_dir, s.sqlite_path.parent, s.piper_voices_dir):
        p.mkdir(parents=True, exist_ok=True)
    return s
