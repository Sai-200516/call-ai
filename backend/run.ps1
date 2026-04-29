# PowerShell bootstrap for Windows (RTX 3060).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path .\.venv)) {
    py -3.11 -m venv .venv
}
. .\.venv\Scripts\Activate.ps1
python -m pip install -U pip uv
uv pip install -e .
uv pip install onnxruntime-gpu

# Ollama model
ollama pull qwen2.5:3b-instruct-q4_K_M

# Optional perf envs
$env:OLLAMA_KEEP_ALIVE = "24h"
$env:OLLAMA_FLASH_ATTENTION = "1"
$env:OLLAMA_NUM_PARALLEL = "1"

New-Item -ItemType Directory -Force -Path .\data\models\piper, .\data\lance, .\data\sqlite, .\data\training\inbox | Out-Null

uvicorn app.main:app --host 127.0.0.1 --port 8765
