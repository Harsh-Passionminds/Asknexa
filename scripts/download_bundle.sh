#!/usr/bin/env bash
# AskNexa offline bundle download script
# Run this on an internet-connected development machine (macOS or Linux)
# Then copy the entire AskNexa directory to the target offline Linux server
#
# IMPORTANT: Set ASKNEXA_TARGET_PYTHON to match the Python version on your
# target Linux server (e.g. 3.10, 3.11, 3.12). Run `python3 --version` on
# the target server first, then use that version here.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
BUNDLE_DIR="$PROJECT_ROOT/bundle"
MODELS_DIR="$PROJECT_ROOT/models"
PACKAGES_DIR="$BUNDLE_DIR/offline-packages"

# Must match `python3 --version` on the offline target Linux server
ASKNEXA_TARGET_PYTHON="${ASKNEXA_TARGET_PYTHON:-3.11}"
SKIP_PACKAGES=false

for arg in "$@"; do
    case "$arg" in
        --skip-packages) SKIP_PACKAGES=true ;;
    esac
done

echo "========================================="
echo " AskNexa Offline Bundle Preparation"
echo " Target Linux Python: ${ASKNEXA_TARGET_PYTHON}"
echo "========================================="

mkdir -p "$BUNDLE_DIR" "$MODELS_DIR/embeddings" "$PACKAGES_DIR"

# Setup AskNexa virtual environment for bundle tools (embedding download, etc.)
VENV_DIR="$PROJECT_ROOT/venv"
if [ ! -d "$VENV_DIR" ]; then
    echo "Creating AskNexa Python virtual environment..."
    python3 -m venv "$VENV_DIR"
fi
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
PYTHON="$VENV_DIR/bin/python"
PIP="$VENV_DIR/bin/pip"

# --- Step 1: Download Python packages for offline Linux install ---
if [ "$SKIP_PACKAGES" = true ]; then
    echo ""
    echo "[1/5] Skipping Python package download (--skip-packages)"
    if [ ! -d "$PACKAGES_DIR" ] || [ -z "$(ls -A "$PACKAGES_DIR" 2>/dev/null)" ]; then
        echo "ERROR: No packages in $PACKAGES_DIR. Run download_bundle_docker.sh first."
        exit 1
    fi
    echo "  Using existing packages in $PACKAGES_DIR"
else
echo ""
echo "[1/5] Downloading Linux Python packages for offline installation..."
echo "  Target: manylinux x86_64, Python ${ASKNEXA_TARGET_PYTHON}"
echo "  (Set ASKNEXA_TARGET_PYTHON if your target server uses a different version)"

"$PIP" install --upgrade pip --quiet

# Clean stale macOS/local wheels from previous failed runs
rm -rf "$PACKAGES_DIR"/*
mkdir -p "$PACKAGES_DIR"

# Download Linux binary wheels only (never build from source on the dev machine).
# Do NOT use --no-binary — that triggers numpy/pandas source builds and fails on macOS.
echo "  Downloading Linux wheels (manylinux x86_64)..."
if ! "$PIP" download \
    -r "$PROJECT_ROOT/backend/requirements.txt" \
    -d "$PACKAGES_DIR" \
    --platform manylinux_2_17_x86_64 \
    --platform manylinux2014_x86_64 \
    --platform manylinux_2_28_x86_64 \
    --python-version "$ASKNEXA_TARGET_PYTHON" \
    --only-binary=:all:; then
    echo ""
    echo "ERROR: Could not download all Linux wheels for Python ${ASKNEXA_TARGET_PYTHON}."
    echo ""
    echo "Use Docker instead (downloads inside a real Linux container):"
    echo "  ASKNEXA_TARGET_PYTHON=${ASKNEXA_TARGET_PYTHON} bash scripts/download_bundle_docker.sh"
    echo ""
    echo "Then re-run this script for models and frontend:"
    echo "  ASKNEXA_TARGET_PYTHON=${ASKNEXA_TARGET_PYTHON} bash scripts/download_bundle.sh --skip-packages"
    exit 1
fi

# Verify critical packages are present (case-insensitive — PyPI uses SQLAlchemy not sqlalchemy)
echo "  Verifying bundle contents..."
package_in_bundle() {
    local pkg="$1"
    find "$PACKAGES_DIR" -maxdepth 1 -iname "${pkg}*.whl" -print -quit 2>/dev/null | grep -q .
}

MISSING=()
for pkg in sqlalchemy fastapi uvicorn pydantic aiosqlite numpy pandas chromadb sentence_transformers; do
    if ! package_in_bundle "$pkg"; then
        MISSING+=("$pkg")
    fi
done

if [ ${#MISSING[@]} -gt 0 ]; then
    echo ""
    echo "ERROR: The following packages are missing Linux wheels:"
    printf '  - %s\n' "${MISSING[@]}"
    echo ""
    echo "Fix — use Docker to download inside Linux (recommended on macOS):"
    echo "  ASKNEXA_TARGET_PYTHON=${ASKNEXA_TARGET_PYTHON} bash scripts/download_bundle_docker.sh"
    exit 1
fi

WHEEL_COUNT=$(find "$PACKAGES_DIR" -name '*.whl' | wc -l | tr -d ' ')
SDIST_COUNT=$(find "$PACKAGES_DIR" -name '*.tar.gz' | wc -l | tr -d ' ')
echo "  Bundle ready: ${WHEEL_COUNT} wheels, ${SDIST_COUNT} source packages"
echo "  Saved to: $PACKAGES_DIR"
fi

# --- Step 2: Install sentence-transformers for embedding model download ---
echo ""
echo "[2/5] Installing AskNexa bundle tools (sentence-transformers)..."
"$PIP" install --quiet sentence-transformers

# --- Step 3: Download embedding model ---
echo ""
echo "[3/5] Downloading AskNexa embedding model (all-MiniLM-L6-v2)..."
"$PYTHON" -c "
from sentence_transformers import SentenceTransformer
from pathlib import Path
model_path = Path('$MODELS_DIR/embeddings/all-MiniLM-L6-v2')
model = SentenceTransformer('all-MiniLM-L6-v2')
model.save(str(model_path))
print(f'Embedding model saved to: {model_path}')
"

# --- Step 4: Download Ollama LLM models ---
echo ""
echo "[4/5] Downloading Ollama LLM models for AskNexa..."
echo "Ensure Ollama is installed on this machine: https://ollama.com"

OLLAMA_MODELS=("llama3.2:3b" "phi3:mini")

if command -v ollama &>/dev/null; then
    for model in "${OLLAMA_MODELS[@]}"; do
        echo "  Pulling $model..."
        ollama pull "$model"
    done

    OLLAMA_EXPORT_DIR="$BUNDLE_DIR/ollama-models"
    mkdir -p "$OLLAMA_EXPORT_DIR"

    echo "  Exporting Ollama models..."
    OLLAMA_HOME="${OLLAMA_MODELS_PATH:-$HOME/.ollama}"
    if [ -d "$OLLAMA_HOME/models" ]; then
        cp -r "$OLLAMA_HOME/models" "$OLLAMA_EXPORT_DIR/"
        echo "  Copied Ollama models to $OLLAMA_EXPORT_DIR/"
    fi
else
    echo "  WARNING: Ollama not found. Install Ollama and re-run this step."
fi

# --- Step 5: Build frontend ---
echo ""
echo "[5/5] Building AskNexa frontend..."
if command -v npm &>/dev/null; then
    cd "$PROJECT_ROOT/frontend"
    npm install
    npm run build
    echo "Frontend built to: $PROJECT_ROOT/frontend/dist"
else
    echo "  WARNING: npm not found. Install Node.js and re-run."
fi

# --- Create bundle manifest ---
cat > "$BUNDLE_DIR/manifest.json" << EOF
{
  "app": "AskNexa",
  "version": "1.0.0",
  "created": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "target_python": "${ASKNEXA_TARGET_PYTHON}",
  "target_platform": "manylinux_x86_64",
  "contents": {
    "python_packages": "offline-packages/",
    "embedding_model": "models/embeddings/all-MiniLM-L6-v2/",
    "ollama_models": "bundle/ollama-models/",
    "frontend": "frontend/dist/"
  },
  "recommended_llm_models": [
    "llama3.2:3b",
    "phi3:mini",
    "qwen2.5:3b"
  ]
}
EOF

echo ""
echo "========================================="
echo " AskNexa bundle preparation complete!"
echo "========================================="
echo ""
echo "Bundle built for Linux Python ${ASKNEXA_TARGET_PYTHON}"
echo ""
echo "Next steps:"
echo "  1. Copy the entire AskNexa directory to the target Linux server"
echo "  2. On the target server, run: sudo bash scripts/install.sh"
echo ""
