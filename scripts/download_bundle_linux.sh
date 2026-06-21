#!/usr/bin/env bash
# AskNexa: Download Python packages ON a Linux machine with internet.
# Use this if:
#   - Your Mac Docker approach is not available
#   - Your target Linux server has temporary internet access
#
# Run directly on the Linux server (or any Linux box), then install offline:
#   bash scripts/download_bundle_linux.sh
#   sudo bash scripts/install.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PACKAGES_DIR="$PROJECT_ROOT/bundle/offline-packages"
VENV_DIR="$PROJECT_ROOT/venv"

echo "========================================="
echo " AskNexa Linux Package Download"
echo " (run on Linux with internet)"
echo "========================================="

if ! command -v python3 &>/dev/null; then
    echo "ERROR: python3 required."
    echo "Install: sudo apt install python3 python3-venv python3-pip"
    exit 1
fi

PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
PY_MINOR="${PYTHON_VERSION#*.}"
echo "Python on this machine: ${PYTHON_VERSION}"

# Ensure venv module is available (Debian/Ubuntu needs python3.X-venv package)
if ! python3 -c "import venv" 2>/dev/null; then
    echo ""
    echo "ERROR: python3-venv is not installed."
    echo "Run: sudo apt install python3.${PY_MINOR}-venv python3-pip"
    exit 1
fi

mkdir -p "$PACKAGES_DIR"
rm -rf "$PACKAGES_DIR"/*
mkdir -p "$PACKAGES_DIR"

# Always recreate venv on Linux (avoids broken venv copied from macOS)
echo "Creating AskNexa virtual environment..."
rm -rf "$VENV_DIR"
if ! python3 -m venv "$VENV_DIR"; then
    echo ""
    echo "ERROR: Failed to create virtual environment."
    echo "Run: sudo apt install python3.${PY_MINOR}-venv python3-pip"
    exit 1
fi

VENV_PYTHON="$VENV_DIR/bin/python"
VENV_PIP="$VENV_DIR/bin/pip"

if [ ! -x "$VENV_PIP" ]; then
    echo "ERROR: venv pip not found at $VENV_PIP"
    echo "Run: sudo apt install python3.${PY_MINOR}-venv python3-pip"
    exit 1
fi

# Use venv pip explicitly — never system pip (PEP 668 externally-managed-environment)
"$VENV_PIP" install --upgrade pip --quiet

echo "Downloading all AskNexa dependencies..."
"$VENV_PIP" download \
    -r "$PROJECT_ROOT/backend/requirements.txt" \
    -d "$PACKAGES_DIR" \
    --prefer-binary

# Verify (case-insensitive)
"$VENV_PYTHON" - <<PYEOF
from pathlib import Path
pkg_dir = Path("$PACKAGES_DIR")
required = ["sqlalchemy", "fastapi", "numpy", "pandas", "chromadb", "sentence_transformers"]
wheels = list(pkg_dir.glob("*.whl"))
missing = [p for p in required if not any(f.name.lower().startswith(p.lower()) for f in wheels)]
if missing:
    print("ERROR: Missing packages:", ", ".join(missing))
    raise SystemExit(1)
print(f"Success: {len(wheels)} wheels downloaded to bundle/offline-packages/")
PYEOF

# Write manifest
cat > "$PROJECT_ROOT/bundle/manifest.json" << EOF
{
  "app": "AskNexa",
  "version": "1.0.0",
  "created": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "target_python": "${PYTHON_VERSION}",
  "target_platform": "linux_native",
  "contents": {
    "python_packages": "offline-packages/"
  }
}
EOF

echo ""
echo "Packages ready. Now run:"
echo "  sudo bash scripts/install.sh"
echo ""
