#!/usr/bin/env bash
# Launcher: creates a venv on first run, installs deps, builds the RAG index, starts the server.
set -e
cd "$(dirname "${BASH_SOURCE[0]}")"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt
[ -f data/rag_index.json ] || python -m backend.rag.ingest
echo "Starting on http://127.0.0.1:8000"
exec python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
