#!/usr/bin/env bash
# AskNexa development startup script

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

cd "$PROJECT_ROOT"

# Activate venv if exists
if [ -d "venv" ]; then
    source venv/bin/activate
fi

# Ensure data dirs exist
mkdir -p data/uploads data/chroma models/embeddings logs

echo "Starting AskNexa backend on http://127.0.0.1:8080"
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
