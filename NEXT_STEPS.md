# Next Steps — call-ai bring-up

End-to-end checklist to go from the freshly generated repo to a working call. Run top-to-bottom; each section is idempotent.

---

## 0. Prerequisites (one-time, install on the laptop)

| Tool | Why | Install |
| --- | --- | --- |
| **Python 3.11** (not 3.13) | `faster-whisper`, `pysqlcipher3`, `unsloth` wheels target 3.10–3.11 | <https://www.python.org/downloads/release/python-3119/> — tick *Add to PATH* |
| **Ollama** | Local LLM runtime | <https://ollama.com/download/windows> |
| **NVIDIA driver ≥ 555** + **CUDA 12.x runtime** | Whisper int8_float16 on RTX 3060 | GeForce Experience or <https://www.nvidia.com/Download/index.aspx> |
| **Android Studio Koala (2024.1.2)** or newer | Build the APK | <https://developer.android.com/studio> |
| **Android platform-tools** (`adb`) | USB tether | bundled with Studio, or <https://developer.android.com/studio/releases/platform-tools> |
| **Git** | clone/commit | <https://git-scm.com/download/win> |

Verify:

```powershell
py -3.11 --version       # Python 3.11.9
ollama --version
nvidia-smi               # shows RTX 3060, driver, CUDA
adb version
```

---

## 1. Backend bring-up

### 1.1 Create venv + install deps

```powershell
cd C:\repo\call-ai\backend
.\run.ps1
```

The script creates `.venv\` (Python 3.11), installs `pyproject.toml` deps, pulls the Ollama model, creates `data/` dirs, and starts uvicorn. **Stop it with Ctrl-C** after you confirm it boots — we still need to do steps 1.2–1.6.

If install fails:

- `pysqlcipher3` has no Windows wheel — that's fine, [app/training/db.py](backend/app/training/db.py) auto-falls back to plain SQLite on Windows.
- `unsloth` / `bitsandbytes` only install with `pip install -e .[train]` — skip unless you want LoRA on this box.
- For onnxruntime GPU: `uv pip install onnxruntime-gpu` (CUDA 12 build).

### 1.2 Pull the LLM

```powershell
ollama pull qwen2.5:3b-instruct-q4_K_M
$env:OLLAMA_KEEP_ALIVE = "24h"
$env:OLLAMA_FLASH_ATTENTION = "1"
$env:OLLAMA_NUM_PARALLEL = "1"
ollama serve   # leave running in its own terminal
```

Persist envs system-wide (recommended):

```powershell
[Environment]::SetEnvironmentVariable("OLLAMA_KEEP_ALIVE","24h","User")
[Environment]::SetEnvironmentVariable("OLLAMA_FLASH_ATTENTION","1","User")
[Environment]::SetEnvironmentVariable("OLLAMA_NUM_PARALLEL","1","User")
```

### 1.3 Download Piper voices

Get the voice + JSON pair for each language you need from <https://huggingface.co/rhasspy/piper-voices/tree/main>. Drop the **`.onnx`** and **`.onnx.json`** files into `backend\data\models\piper\`.

Minimum (English):

```text
data\models\piper\en_US-amy-medium.onnx
data\models\piper\en_US-amy-medium.onnx.json
```

Multilingual additions (filenames must match [app/tts/voice_router.py](backend/app/tts/voice_router.py) `LANG_TO_VOICE` map):

| Lang | File |
| --- | --- |
| hi  | `hi_IN-pratham-medium.onnx` |
| es  | `es_ES-mls_10246-low.onnx` |
| fr  | `fr_FR-siwis-medium.onnx` |
| de  | `de_DE-thorsten-medium.onnx` |
| pt  | `pt_BR-faber-medium.onnx` |

Also install Piper itself so the binary is on PATH:

```powershell
# Easiest: pipx
pip install piper-tts
piper --version
```

### 1.4 (Optional but recommended) Embedding + reranker ONNX

For real RAG quality:

```powershell
# bge-m3 multilingual embedding (1024d)
huggingface-cli download BAAI/bge-m3 --local-dir data\models\bge-m3 --include "*.onnx" "*.json" "*.txt"
# bge-reranker-v2-m3
huggingface-cli download BAAI/bge-reranker-v2-m3 --local-dir data\models\bge-reranker-v2-m3 --include "*.onnx" "*.json" "*.txt"
```

Without these the system uses a deterministic hash embedder — fine for smoke tests, poor for real recall.

### 1.5 Configure secrets

```powershell
copy .env.example .env
notepad .env
```

Set at minimum:

```ini
WS_HMAC_SECRET=<paste 64 hex chars>     # generate: python -c "import secrets; print(secrets.token_hex(32))"
ADMIN_USER=admin
ADMIN_PASSWORD=<strong password>
SQLITE_KEY_KEYRING_NAME=call-ai
```

Generate the SQLite/SQLCipher key into the OS keyring (one-time):

```powershell
python -c "import secrets, keyring; keyring.set_password('call-ai', 'sqlcipher', secrets.token_hex(32))"
```

### 1.6 Smoke tests

```powershell
.\.venv\Scripts\Activate.ps1
pip install pytest pytest-asyncio
pytest tests\
```

Expect **6 passed**. If any fail, fix before moving on — they cover the FSM, intent classifier, PII masking, HMAC token, ringbuffer.

### 1.7 Launch backend + admin UI

```powershell
.\run.ps1     # uvicorn on 127.0.0.1:8765
```

Open <http://127.0.0.1:8765/admin> → log in with `ADMIN_USER` / `ADMIN_PASSWORD`. You should see Home/Knowledge/Examples/Calls/Leads/Analytics tabs.

### 1.8 Seed knowledge + few-shots (in the admin UI)

1. **`/admin/kb`** — upload your product PDF / pitch deck / FAQ. Set language (`en`) and tags (`product,pricing,faq`). Wait for "ingested N chunks".
2. **`/admin/examples`** — add 5–10 ideal customer-says ↔ ideal-reply pairs per dialogue state (INTRO, QUALIFY, PITCH, OBJECTION, CLOSE, WRAP). These become few-shot context inside the prompt.
3. **`/admin/leads`** — (when ready) seed leads. Mark `consent=true` only after disclosure script.

---

## 2. Android bring-up

### 2.1 Open project + sync

1. Android Studio → **Open** → `C:\repo\call-ai\android`
2. Wait for Gradle sync. Accept SDK component installs (compileSdk 35, NDK as prompted).
3. **Build → Make Project** (`Ctrl+F9`). Should compile clean.

### 2.2 Set the shared HMAC secret

Edit [android/app/src/main/kotlin/com/callai/call/CallController.kt](android/app/src/main/kotlin/com/callai/call/CallController.kt):

```kotlin
private val secret: ByteArray = "<paste the SAME hex string from backend .env>".toByteArray()
private val deviceId = "phone-001"
```

`secret` must be **byte-identical** between Android and backend, otherwise the WS handshake closes with code 4401.

### 2.3 Plug in phone (USB)

1. Phone → Settings → About → tap *Build number* 7× → enable Developer options.
2. Developer options → enable **USB debugging**.
3. Plug in via USB. On the phone tap **Allow** for the RSA key prompt.
4. Verify:

   ```powershell
   adb devices       # should list one device
   ```

### 2.4 Install + run the app

In Android Studio: select the device → **Run** (`Shift+F10`).

Or from CLI:

```powershell
cd C:\repo\call-ai\android
.\gradlew assembleDebug
adb install -r app\build\outputs\apk\debug\app-debug.apk
```

### 2.5 USB tether the WebSocket

Run **once per USB reconnect**:

```powershell
adb reverse tcp:8765 tcp:8765
```

This makes `ws://127.0.0.1:8765` on the phone tunnel to the laptop's localhost.

### 2.6 First call (laptop dev mode, no SIP yet)

1. On the phone, open **call-ai**.
2. Grant mic + Manage Calls permissions.
3. Backend URL field: leave `ws://127.0.0.1:8765`.
4. Tap **Connect backend** — laptop logs should show `WebSocket /ws/call accepted`.
5. Tap **Dial** (the SIP URI is ignored in dev mode). Speak into the phone. The phone speaker should play the AI response within ~800 ms.
6. In the laptop admin UI go to **/admin/calls** — your call should appear with a transcript and outcome.

If you don't hear audio:

- Check the laptop terminal for Piper subprocess errors — usually a missing `.onnx.json` companion file.
- Check `nvidia-smi` while talking — Whisper should briefly show 30–60% GPU.
- Watch the phone's logcat: `adb logcat -s call-ai`.

---

## 3. SIP / real cellular calls (when dev mode works)

The `SipManagerPjsip` class in the Android project is a **skeleton**. To make real PSTN calls you need to add PJSIP:

1. Build PJSIP for Android (arm64-v8a + armeabi-v7a) with SWIG Java/JNI bindings — follow <https://docs.pjsip.org/en/latest/get-started/android/build_instructions.html>. This produces `pjsua2.aar` (or a `.so` + `.jar` pair).
2. Copy `pjsua2.aar` into `android\app\libs\`.
3. In [android/app/build.gradle.kts](android/app/build.gradle.kts) uncomment:

   ```kotlin
   implementation(files("libs/pjsua2.aar"))
   ```

4. Get a SIP trunk account — recommended: Twilio Elastic SIP Trunking, Telnyx, or your own Asterisk/FreeSWITCH gateway. You'll get a SIP URI, username, password, and a phone number to dial out from.
5. Implement the TODOs in [android/app/src/main/kotlin/com/callai/call/SipManagerPjsip.kt](android/app/src/main/kotlin/com/callai/call/SipManagerPjsip.kt):
   - `Endpoint.libCreate/libInit/transportCreate(UDP)/libStart`
   - `Account.create()` with your SIP credentials
   - Subclass `Call`, override `onCallMediaState()` to attach an `AudioMedia` custom port
   - In the port: forward 16 kHz PCM from PJSIP into `onFarEndPcm`, and write `injectFarEndPcm` payload back into PJSIP
6. Re-test with **/admin/calls** open. Outbound calls should now traverse: PSTN customer → SIP trunk → PJSIP → AudioBridge → backend STT → LLM → TTS → AudioBridge → SIP → customer.

---

## 4. Optional: nightly LoRA fine-tuning

Only useful after you have **≥200 supervisor-edited turns** (see `/admin/calls/{id}` → edit assistant turns).

1. On a workstation with ≥16 GB VRAM (or use Colab Pro):

   ```powershell
   pip install -e .[train]
   python -m app.training.lora_nightly --run
   ```

2. Output: a GGUF adapter that gets hot-swapped into the running Ollama model via `ollama create call-ai:latest -f Modelfile`.
3. Schedule via Task Scheduler (Windows) at 03:00:

   ```powershell
   schtasks /Create /SC DAILY /ST 03:00 /TN "call-ai-lora" /TR "C:\repo\call-ai\backend\.venv\Scripts\python.exe -m app.training.lora_nightly --run"
   ```

---

## 5. Optional: CRM sync

Set in `.env`:

```ini
CRM_BACKEND=hubspot       # or: gsheets | zoho | none
CRM_API_KEY=<token>
CRM_SHEET_ID=<id>         # gsheets only
```

Outcomes are pushed automatically when a call ends. See [app/crm/](backend/app/crm/) for backend-specific config.

---

## 6. Troubleshooting cheat sheet

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| WS closes with code **4401** | HMAC secret mismatch | Re-copy `WS_HMAC_SECRET` into Android `CallController.secret` |
| Whisper takes 1–2 s per turn | Falling back to CPU | Check `nvidia-smi`; confirm `WHISPER_DEVICE=cuda` in `.env`; reinstall `ctranslate2` with CUDA |
| TTS silent | Piper binary not on PATH OR voice JSON missing | `where piper`; verify both `.onnx` and `.onnx.json` |
| LLM first token > 500 ms | Ollama cold | Make sure `OLLAMA_KEEP_ALIVE=24h` is set in the **same shell** that started `ollama serve` |
| Phone says "connecting" forever | `adb reverse` not active | Re-run `adb reverse tcp:8765 tcp:8765` |
| Admin UI shows 0 KB chunks after upload | Embedder failed silently | Check uvicorn log for ONNX errors; falls back to hash embedder which still indexes |
| `pysqlcipher3` install fails on Windows | No wheel | Expected — code falls back to plain SQLite on Windows |

---

## 7. Production hardening (later)

- [ ] Replace `usesCleartextTraffic="true"` in `AndroidManifest.xml` with WSS + self-signed cert pinning
- [ ] Wire real Opus encoder/decoder in `OpusCodec.kt` (drop `io.github.theeasiestway:opus` artifact)
- [ ] Enable `pysqlcipher3` on a Linux deployment for at-rest encryption
- [ ] Move HMAC secret out of source — use Android Keystore + EncryptedSharedPreferences
- [ ] Add a kill-switch DTMF code that immediately wraps + drops the call
- [ ] Lock GPU clocks: `nvidia-smi -lgc 1500,1500` (test stability first)
- [ ] Disable Defender real-time scan on `data\` and `.venv\` (perf only, on a trusted box)
- [ ] Set up daily `pg_dump`-style export of the encrypted SQLite for backup

---

## 8. Definition of done for v0

- [ ] `pytest tests\` → 6 passed
- [ ] Admin UI loads, knowledge ingest works, kb chunk count > 0
- [ ] Phone connects to backend; mic→STT→LLM→TTS round-trip < 1 s p50
- [ ] One call appears in `/admin/calls` with transcript + outcome
- [ ] Supervisor edit on an assistant turn persists (refresh the page)
- [ ] A/B variant rows visible in `/admin/analytics` after 5+ calls

When all 6 boxes are checked, the v0 system is live. Then proceed to section 3 (real SIP) and section 4 (LoRA) to start the sales-lift flywheel.
