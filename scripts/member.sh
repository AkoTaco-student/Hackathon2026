#!/usr/bin/env bash
# TCS Digital Assistance – member web app.
#   scripts/member.sh          make sure the hub is running, then open the member app in the browser
#   scripts/member.sh --url    just print the URL (e.g. to open it on another device)
# The app is served by the hub (no build step). For phones on the same Wi-Fi, set in .env:
#   SENTINEL_MEMBER_HOST=0.0.0.0  SENTINEL_MEMBER_TLS=true  SENTINEL_MEMBER_URL=https://<laptop-ip>:8080
#   SENTINEL_SERVER_SANS=<laptop-ip>   then: python scripts/pki.py bootstrap --force
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
PY="${PYTHON:-$ROOT/.venv/bin/python}"
[[ -x "$PY" ]] || PY="$(command -v python3)"
URL="$("$PY" -c "from core.config import get_settings as g; print(g().member_public_url)")"
if [[ "${1:-}" == "--url" ]]; then echo "$URL"; exit 0; fi

if ! curl -fsSk "$URL/health" >/dev/null 2>&1; then
  echo "Hub not running - starting it in the background (scripts/sentinel.sh down stops it)"
  mkdir -p var/run var/logs
  [[ -f certificates/issued/sentinel-hub/cert.pem ]] || "$PY" scripts/pki.py bootstrap
  nohup "$PY" -m hub.server >>var/logs/hub.log 2>&1 &
  echo $! > var/run/hub.pid
  for _ in $(seq 1 40); do curl -fsSk "$URL/health" >/dev/null 2>&1 && break; sleep 0.25; done
fi
[[ -f app/member/js/vendor/jsquash-webp/encode.js ]] || echo "Note: WASM WebP encoder not vendored (scripts/fetch_vendor.sh); the app falls back to canvas WebP / PNG."
echo "TCS Digital Assistance: $URL"
if command -v open >/dev/null; then open "$URL"; elif command -v xdg-open >/dev/null; then xdg-open "$URL" >/dev/null 2>&1 & fi
