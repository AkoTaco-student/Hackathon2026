#!/usr/bin/env bash
# One-time setup on macOS (Apple Silicon or Intel).
#   scripts/setup_macos.sh
# Installs system packages with Homebrew, creates .venv, issues certificates,
# and builds the C++ SentinelMedia QML plugin.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

command -v brew >/dev/null || { echo "Install Homebrew first: https://brew.sh" >&2; exit 1; }
echo "==> Homebrew packages (qt, pyside, ffmpeg, tesseract + languages, cmake, pkg-config, node)"
brew install qt pyside ffmpeg tesseract tesseract-lang cmake pkg-config node

# Use the Python that Homebrew's PySide6 is built for, so the dashboard, PySide6
# and the C++ plugin all share ONE Qt (brew's). The venv sees brew's PySide6.
PYSIDE_PY=""
for candidate in "$(brew --prefix)/bin/python3.13" "$(brew --prefix)/bin/python3.12" "$(brew --prefix)/bin/python3"; do
  if [[ -x "$candidate" ]] && "$candidate" -c "import PySide6" 2>/dev/null; then PYSIDE_PY="$candidate"; break; fi
done
if [[ -z "$PYSIDE_PY" ]]; then
  echo "Could not find a Homebrew python with PySide6; falling back to pip PySide6 (plugin will use aqtinstall Qt)." >&2
  PYSIDE_PY="$(command -v python3)"
  SYSTEM_SITE=""
else
  SYSTEM_SITE="--system-site-packages"
fi
echo "==> Python: $PYSIDE_PY"
"$PYSIDE_PY" -m venv $SYSTEM_SITE .venv
source .venv/bin/activate
python -m pip install --upgrade pip >/dev/null
if [[ -n "$SYSTEM_SITE" ]]; then
  grep -v '^PySide6' requirements.txt > .venv/requirements.nopyside.txt
  python -m pip install -r .venv/requirements.nopyside.txt
else
  python -m pip install -r requirements.txt
fi
[[ -f .env ]] || cp .env.example .env

echo "==> Certificates (from certificates/certs/ca_dir)"
python scripts/pki.py check || true
python scripts/pki.py bootstrap

echo "==> WebAssembly WebP encoder for the member app"
scripts/fetch_vendor.sh || echo "(optional) WebP WASM encoder not vendored; the member app falls back to canvas encoding"

echo "==> C++ FFmpeg media plugin"
PYTHON="$ROOT/.venv/bin/python" video_backend/build_macos.sh

echo "==> Tests"
python -m pytest -q

cat <<'MSG'

Setup complete.
  1. (optional) Apertus 8B + TCS fine-tune, on this Mac:
       hf download swiss-ai/Apertus-8B-Instruct-2509 --local-dir ./apertus-8b
       scripts/sentinel.sh model-setup && scripts/sentinel.sh model-start
  2. TCS backend + Intelligence Desk:   scripts/sentinel.sh up
  3. Member app (TCS Digital Assistance): scripts/member.sh
  4. Demo: Overview page -> "Start" (or: scripts/sentinel.sh scenario)
MSG
