#!/usr/bin/env bash
# Bootstrap the backend on Linux/macOS.
set -euo pipefail
cd "$(dirname "$0")"

python3.11 -m venv .venv
source .venv/bin/activate
pip install -U pip uv
uv pip install -e .

# Pull Ollama model (assumes ollama is installed and running)
ollama pull qwen2.5:3b-instruct-q4_K_M || true

# Pre-create data dirs
mkdir -p data/models/piper data/lance data/sqlite data/training/inbox

# Run
exec uvicorn app.main:app --host 127.0.0.1 --port 8765
