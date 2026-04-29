"""Map detected language code to a Piper voice file (relative to voices_dir).

Voice files must be placed under ``data/models/piper/<voice>.onnx`` with
matching ``.onnx.json``. Download from
https://github.com/rhasspy/piper/blob/master/VOICES.md
"""
from __future__ import annotations

from pathlib import Path

# Reasonable defaults; user can override via files present on disk.
LANG_TO_VOICE = {
    "en": "en_US-amy-medium",
    "hi": "hi_IN-pratham-medium",
    "es": "es_MX-claude-medium",
    "fr": "fr_FR-siwis-medium",
    "de": "de_DE-thorsten-medium",
    "pt": "pt_BR-faber-medium",
    "ar": "ar_JO-kareem-medium",
    "ru": "ru_RU-ruslan-medium",
    "zh": "zh_CN-huayan-medium",
}


def voice_for(language: str | None, voices_dir: Path, default: str) -> str:
    if not language:
        return default
    code = language.split("-")[0].lower()
    candidate = LANG_TO_VOICE.get(code, default)
    if not (voices_dir / f"{candidate}.onnx").exists():
        return default
    return candidate
