#!/usr/bin/env bash
# AskNexa installation script for offline Linux target server (no GPU)
# Run after copying the AskNexa bundle from a development machine

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
ASKNEXA_USER="${ASKNEXA_USER:-asknexa}"
ASKNEXA_PORT="${ASKNEXA_PORT:-8080}"
ASKNEXA_SERVICE_NAME="${ASKNEXA_SERVICE_NAME:-asknexa}"
VENV_DIR="$INSTALL_DIR/venv"
PACKAGES_DIR="$INSTALL_DIR/bundle/offline-packages"
SERVICE_FILE="/etc/systemd/system/${ASKNEXA_SERVICE_NAME}.service"

echo "========================================="
echo " AskNexa Offline Installation"
echo " Version 1.2.0"
echo "========================================="

# --- Check prerequisites ---
echo ""
echo "[1/7] Checking prerequisites..."

if ! command -v python3 &>/dev/null; then
    echo "ERROR: Python 3 is required. Install with: sudo apt install python3 python3-venv python3-pip"
    exit 1
fi

PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
echo "  Python version: $PYTHON_VERSION"

# Check bundle manifest for Python version mismatch
MANIFEST="$INSTALL_DIR/bundle/manifest.json"
if [ -f "$MANIFEST" ]; then
    BUNDLE_PYTHON=$(python3 -c "import json; print(json.load(open('$MANIFEST')).get('target_python', 'unknown'))" 2>/dev/null || echo "unknown")
    if [ "$BUNDLE_PYTHON" != "unknown" ] && [ "$BUNDLE_PYTHON" != "$PYTHON_VERSION" ]; then
        echo ""
        echo "  WARNING: Bundle was built for Python ${BUNDLE_PYTHON} but target has Python ${PYTHON_VERSION}"
        echo "  Re-run on dev machine: ASKNEXA_TARGET_PYTHON=${PYTHON_VERSION} bash scripts/download_bundle.sh"
        echo ""
    fi
fi

# --- Create data directories ---
echo ""
echo "[2/7] Creating AskNexa data directories..."
mkdir -p "$INSTALL_DIR/data/uploads"
mkdir -p "$INSTALL_DIR/data/chroma"
mkdir -p "$INSTALL_DIR/data/tts"
mkdir -p "$INSTALL_DIR/data/presentations"
mkdir -p "$INSTALL_DIR/logs"

# --- Setup Python virtual environment ---
echo ""
echo "[3/7] Setting up Python virtual environment..."

PY_MINOR="${PYTHON_VERSION#*.}"
if ! python3 -c "import venv" 2>/dev/null; then
    echo "ERROR: python3-venv not installed."
    echo "Run: sudo apt install python3.${PY_MINOR}-venv python3-pip"
    exit 1
fi

# Service user (when run via sudo, use the real user not root)
SERVICE_USER="${SUDO_USER:-$USER}"
if [ "$SERVICE_USER" = "root" ]; then
    SERVICE_USER="${ASKNEXA_USER:-asknexa}"
fi

venv_is_valid() {
    [ -x "$VENV_DIR/bin/python" ] && "$VENV_DIR/bin/python" -c "import sys" 2>/dev/null
}

if venv_is_valid; then
    echo "  Using existing virtual environment"
else
    if [ -d "$VENV_DIR" ]; then
        echo "  Removing broken or incompatible virtual environment..."
        rm -rf "$VENV_DIR"
    fi
    echo "  Creating virtual environment at $VENV_DIR ..."
    if ! python3 -m venv "$VENV_DIR"; then
        echo "ERROR: Failed to create venv."
        echo "Run: sudo apt install python3.${PY_MINOR}-venv python3-pip"
        exit 1
    fi
    if ! venv_is_valid; then
        echo "ERROR: Virtual environment was created but python is not usable."
        exit 1
    fi
    echo "  Virtual environment ready"
fi

VENV_PYTHON="$VENV_DIR/bin/python"
VENV_PIP="$VENV_DIR/bin/pip"

# --- Install Python packages offline ---
echo ""
echo "[4/7] Installing AskNexa Python dependencies..."
if [ ! -d "$PACKAGES_DIR" ] || [ -z "$(ls -A "$PACKAGES_DIR" 2>/dev/null)" ]; then
    echo "ERROR: Offline packages not found at $PACKAGES_DIR"
    echo "Run download_bundle.sh on your dev machine first, then copy the bundle to this server."
    exit 1
fi

PACKAGE_COUNT=$(ls -1 "$PACKAGES_DIR" | wc -l | tr -d ' ')
echo "  Found ${PACKAGE_COUNT} packages in offline bundle"

# Verify critical packages (case-insensitive — wheel is SQLAlchemy-*.whl not sqlalchemy-*.whl)
"$VENV_PYTHON" - <<PYEOF
from pathlib import Path
pkg_dir = Path("$PACKAGES_DIR")
required = ["sqlalchemy", "fastapi", "numpy", "pandas"]
wheels = list(pkg_dir.glob("*.whl"))
missing = [p for p in required if not any(f.name.lower().startswith(p.lower()) for f in wheels)]
if missing:
    print("")
    print("ERROR: Missing from offline bundle:", ", ".join(missing))
    print("Sample wheels present:", ", ".join(sorted(f.name for f in wheels)[:5]))
    raise SystemExit(1)
print("  Verified critical packages in bundle")
PYEOF

"$VENV_PIP" install --upgrade pip --quiet

if ! "$VENV_PIP" install \
    --no-index \
    --find-links="$PACKAGES_DIR" \
    --prefer-binary \
    -r "$INSTALL_DIR/backend/requirements.txt"; then
    echo ""
    echo "ERROR: Offline package install failed."
    echo ""
    echo "Common causes:"
    echo "  1. Bundle was built on macOS without Linux wheels"
    echo "  2. Python version mismatch (bundle vs target server)"
    echo ""
    echo "Fix: On dev machine with internet, run:"
    echo "  ASKNEXA_TARGET_PYTHON=${PYTHON_VERSION} bash scripts/download_bundle_docker.sh"
    echo "Then re-copy AskNexa to this server and re-run install.sh"
    exit 1
fi

echo "  Python dependencies installed successfully"

if [ ! -x "$VENV_DIR/bin/uvicorn" ]; then
    echo ""
    echo "ERROR: uvicorn was not installed into the virtual environment."
    echo "  Expected: $VENV_DIR/bin/uvicorn"
    echo ""
    echo "Re-run this script after fixing the offline bundle, or install manually:"
    echo "  $VENV_PIP install --no-index --find-links=$PACKAGES_DIR -r $INSTALL_DIR/backend/requirements.txt"
    exit 1
fi

if ! "$VENV_DIR/bin/python" -c "import uvicorn, fastapi" 2>/dev/null; then
    echo ""
    echo "ERROR: Virtual environment is missing uvicorn or fastapi."
    echo "  Python: $VENV_DIR/bin/python"
    exit 1
fi

echo "  Verified uvicorn in virtual environment"

# --- Install Ollama if not present ---
echo ""
echo "[5/7] Setting up Ollama for AskNexa LLM inference..."
if ! command -v ollama &>/dev/null; then
    echo "  Installing Ollama..."
    curl -fsSL https://ollama.com/install.sh | sh 2>/dev/null || {
        echo "  WARNING: Could not install Ollama automatically."
        echo "  Install Ollama manually: curl -fsSL https://ollama.com/install.sh | sh"
    }
fi

# Import bundled Ollama models if available
OLLAMA_BUNDLE="$INSTALL_DIR/bundle/ollama-models"
if [ -d "$OLLAMA_BUNDLE/models" ]; then
    echo "  Importing bundled Ollama models..."
    mkdir -p "$HOME/.ollama"
    cp -r "$OLLAMA_BUNDLE/models/"* "$HOME/.ollama/models/" 2>/dev/null || true
fi

# Start Ollama service and load default model
if command -v ollama &>/dev/null; then
    if ! pgrep -x ollama &>/dev/null; then
        ollama serve &>/dev/null &
        sleep 3
    fi

    DEFAULT_MODEL="llama3.2:3b"
    if ollama list 2>/dev/null | grep -q "$DEFAULT_MODEL"; then
        echo "  Model $DEFAULT_MODEL is available"
    else
        echo "  Attempting to pull $DEFAULT_MODEL (requires internet)..."
        ollama pull "$DEFAULT_MODEL" 2>/dev/null || echo "  Model not available. Import models manually."
    fi
fi

# --- Verify embedding model ---
echo ""
echo "[6/7] Verifying AskNexa embedding model..."
EMBED_PATH="$INSTALL_DIR/models/embeddings/all-MiniLM-L6-v2"
STATIC_PATH="$INSTALL_DIR/backend/static/index.html"
if [ -d "$EMBED_PATH" ]; then
    echo "  Embedding model found at: $EMBED_PATH"
else
    echo "  WARNING: Embedding model not found. Run download_bundle.sh on dev machine."
fi
if [ -f "$STATIC_PATH" ] || [ -f "$INSTALL_DIR/frontend/dist/index.html" ]; then
    echo "  AskNexa UI found (backend/static or frontend/dist)"
else
    echo "  WARNING: AskNexa UI not found. Copy backend/static/ to the server."
fi

PIPER_BIN="$INSTALL_DIR/models/piper/piper"
TTS_MODELS="$INSTALL_DIR/models/tts"
if [ -x "$PIPER_BIN" ]; then
    echo "  Piper TTS engine found at: $PIPER_BIN"
else
    echo "  WARNING: Piper TTS not found. Re-run download_bundle.sh for text-to-audio support."
fi
if [ -d "$TTS_MODELS" ] && [ -n "$(ls -A "$TTS_MODELS" 2>/dev/null)" ]; then
    echo "  TTS voice models found at: $TTS_MODELS"
else
    echo "  WARNING: TTS voice models missing. Re-run download_bundle.sh."
fi
if [ -f "$PIPER_BIN" ]; then
    chmod +x "$PIPER_BIN"
fi

# --- Create systemd service ---
echo ""
echo "[7/7] Creating AskNexa systemd service..."
sudo tee "$SERVICE_FILE" > /dev/null << EOF
[Unit]
Description=AskNexa Offline RAG AI Chatbot (${ASKNEXA_SERVICE_NAME})
After=network.target ollama.service

[Service]
Type=simple
User=$SERVICE_USER
WorkingDirectory=$INSTALL_DIR
Environment=ASKNEXA_DATA_DIR=$INSTALL_DIR/data
Environment=PATH=$VENV_DIR/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=$VENV_DIR/bin/uvicorn app.main:app --host 0.0.0.0 --port $ASKNEXA_PORT --app-dir $INSTALL_DIR/backend
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

if [ ! -x "$VENV_DIR/bin/uvicorn" ]; then
    echo "ERROR: Refusing to register systemd service — uvicorn missing at $VENV_DIR/bin/uvicorn"
    exit 1
fi

sudo systemctl daemon-reload
sudo systemctl enable "${ASKNEXA_SERVICE_NAME}.service"

# --- Create environment file ---
cat > "$INSTALL_DIR/.env" << EOF
# AskNexa environment configuration
ASKNEXA_SECRET_KEY=$(openssl rand -hex 32 2>/dev/null || python3 -c "import secrets; print(secrets.token_hex(32))")
ASKNEXA_DEFAULT_LLM_MODEL=llama3.2:3b
ASKNEXA_OLLAMA_BASE_URL=http://127.0.0.1:11434
ASKNEXA_EMBEDDING_MODEL_PATH=$INSTALL_DIR/models/embeddings/all-MiniLM-L6-v2
EOF

echo ""
echo "========================================="
echo " AskNexa installation complete!"
echo "========================================="
echo ""
echo "Default admin credentials:"
echo "  Username: admin"
echo "  Password: AskNexa@Admin123"
echo "  (You will be required to change this on first login)"
echo ""
echo "Start AskNexa:"
echo "  sudo systemctl start ${ASKNEXA_SERVICE_NAME}"
echo ""
echo "Access AskNexa at:"
echo "  http://<server-ip>:$ASKNEXA_PORT"
echo ""
echo "Check status:"
echo "  sudo systemctl status ${ASKNEXA_SERVICE_NAME}"
echo "  sudo journalctl -u ${ASKNEXA_SERVICE_NAME} -f"
echo ""
