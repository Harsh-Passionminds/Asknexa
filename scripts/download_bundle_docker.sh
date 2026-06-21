#!/usr/bin/env bash
# AskNexa: Download Linux Python packages using Docker (recommended on macOS)
# Downloads inside a real Linux container — no source builds on your Mac.
#
# Usage:
#   ASKNEXA_TARGET_PYTHON=3.12 bash scripts/download_bundle_docker.sh
#
# Then finish the bundle (models + frontend):
#   ASKNEXA_TARGET_PYTHON=3.12 bash scripts/download_bundle.sh --skip-packages

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PACKAGES_DIR="$PROJECT_ROOT/bundle/offline-packages"
ASKNEXA_TARGET_PYTHON="${ASKNEXA_TARGET_PYTHON:-3.11}"

echo "========================================="
echo " AskNexa Docker Linux Package Download"
echo " Target Python: ${ASKNEXA_TARGET_PYTHON}"
echo "========================================="

if ! command -v docker &>/dev/null; then
    echo "ERROR: Docker is required for reliable Linux wheel downloads from macOS."
    echo "Install Docker Desktop: https://www.docker.com/products/docker-desktop/"
    exit 1
fi

case "$ASKNEXA_TARGET_PYTHON" in
    3.10|3.11|3.12) PY_TAG="$ASKNEXA_TARGET_PYTHON" ;;
    *)
        echo "ERROR: Unsupported ASKNEXA_TARGET_PYTHON=${ASKNEXA_TARGET_PYTHON}"
        echo "Supported: 3.10, 3.11, 3.12"
        exit 1
        ;;
esac

mkdir -p "$PACKAGES_DIR"
rm -rf "$PACKAGES_DIR"/*
mkdir -p "$PACKAGES_DIR"

echo "Downloading packages inside python:${PY_TAG}-slim container..."

docker run --rm \
    -v "$PROJECT_ROOT:/asknexa" \
    "python:${PY_TAG}-slim" \
    bash -c "
        set -e
        apt-get update -qq
        apt-get install -y -qq gcc g++ > /dev/null
        pip install --upgrade pip --quiet
        pip download \
            -r /asknexa/backend/requirements.txt \
            -d /asknexa/bundle/offline-packages \
            --prefer-binary
        echo 'Verifying critical packages...'
        python3 - <<'PYEOF'
import sys
from pathlib import Path
pkg_dir = Path("/asknexa/bundle/offline-packages")
required = ["sqlalchemy", "fastapi", "numpy", "pandas", "chromadb", "sentence_transformers"]
wheels = list(pkg_dir.glob("*.whl"))
missing = [p for p in required if not any(f.name.lower().startswith(p.lower()) for f in wheels)]
if missing:
    print("MISSING:", ", ".join(missing))
    sys.exit(1)
print(f"Downloaded {len(wheels)} wheels")
PYEOF
    "

WHEEL_COUNT=$(find "$PACKAGES_DIR" -name '*.whl' 2>/dev/null | wc -l | tr -d ' ')
echo ""
echo "Success: ${WHEEL_COUNT} packages saved to bundle/offline-packages/"
echo ""
echo "Next — download models and build frontend:"
echo "  ASKNEXA_TARGET_PYTHON=${ASKNEXA_TARGET_PYTHON} bash scripts/download_bundle.sh --skip-packages"
echo ""
