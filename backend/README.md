# call-ai backend

Real-time AI cold-calling agent — laptop-side (FastAPI + faster-whisper +
Ollama + Piper + LanceDB RAG + nightly LoRA + admin UI). Pairs with the
Android app in `../android/`.

## Hardware target

- Laptop: RTX 3060 Mobile 6 GB, 16+ GB RAM, x86_64
- Phone: Android 12+ tethered over **USB** (no cleartext WAN)

## One-time setup

### 1. Python 3.11 + venv

```powershell
# Windows
.\run.ps1   # this is idempotent — first run installs everything
```

```bash
# Linux/macOS
./run.sh
```

The script will:

1. Create a `.venv/` with Python 3.11
2. `pip install -e .` (FastAPI, faster-whisper, lancedb, opuslib, presidio, …)
3. `ollama pull qwen2.5:3b-instruct-q4_K_M`
4. Create `data/` directories
5. Launch `uvicorn app.main:app --host 127.0.0.1 --port 8765`

### 2. Ollama runtime envs (recommended for latency)

```powershell
$env:OLLAMA_KEEP_ALIVE = "24h"
$env:OLLAMA_FLASH_ATTENTION = "1"
$env:OLLAMA_NUM_PARALLEL = "1"
```

### 3. Piper voice models

Download from <https://github.com/rhasspy/piper/releases> (or `huggingface.co/rhasspy/piper-voices`)
and drop into `data/models/piper/`. At minimum:

- `en_US-amy-medium.onnx` + `en_US-amy-medium.onnx.json`

Add more for multilingual: `hi_IN-pratham-medium`, `es_ES-mls_10246-low`, `fr_FR-siwis-medium`, etc. See `app/tts/voice_router.py` for the full map.

### 4. (Optional) bge-m3 + reranker ONNX

For high-quality multilingual RAG, place ONNX exports under:

- `data/models/bge-m3-onnx/model.onnx` (+ tokenizer files)
- `data/models/bge-reranker-v2-m3-onnx/model.onnx` (+ tokenizer files)

Without them the system falls back to a deterministic hash embedder (works for smoke tests but poor recall).

### 5. Configure secrets

```powershell
copy .env.example .env
# Then edit .env — at minimum set:
#   WS_HMAC_SECRET   (32+ random bytes; same value goes in Android CallController)
#   ADMIN_USER / ADMIN_PASSWORD
#   SQLITE_KEY_KEYRING_NAME  (a service name for OS keyring)
```

On first launch, generate the SQLite encryption key in keyring:

```powershell
python -c "import secrets, keyring; keyring.set_password('call-ai', 'sqlcipher', secrets.token_hex(32))"
```

### 6. Connect the phone (USB tether)

```powershell
adb reverse tcp:8765 tcp:8765
```

Re-run after every reconnect. The Android app then dials `ws://127.0.0.1:8765/ws/call`.

## Run

```powershell
.\run.ps1
```

Open the admin UI at <http://127.0.0.1:8765/admin> (HTTP Basic — credentials from `.env`).

## Day-to-day

- **Ingest knowledge:** `/admin/kb` → upload PDF/MD/DOCX/TXT
- **Add few-shots:** `/admin/examples`
- **Review calls:** `/admin/calls/{id}` — supervisor edits become LoRA training data
- **A/B + analytics:** `/admin/analytics`
- **Nightly LoRA:** `python -m app.training.lora_nightly --run` (cron at 03:00)

## Latency tips

- Run Ollama with `OLLAMA_KEEP_ALIVE=24h` so the model stays warm
- Pin power plan to "High Performance"; lock GPU clocks via `nvidia-smi -lgc`
- Disable Windows Defender real-time scan on the `data/` and `.venv/` dirs
- Use `adb reverse` (USB) — never WAN — for the WebSocket
- Keep the phone screen on during calls (`KEEP_SCREEN_ON` is set in the Compose UI)

## Tests

```powershell
.\.venv\Scripts\Activate.ps1
pip install pytest pytest-asyncio
pytest tests/
```

These cover the FSM, intent classifier, PII masking, HMAC token, and ringbuffer
without needing GPU/Ollama/Piper.
