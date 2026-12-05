#!/usr/bin/env bash
# Swiss Sentinel – TCS backend (hub + TCS Intelligence Desk).
#   scripts/sentinel.sh up            hub in the background, TCS Intelligence Desk in front
#   scripts/sentinel.sh start         hub only, in the background (no Desk window)
#   scripts/sentinel.sh down          stop the hub
#   scripts/sentinel.sh status        show service state and URLs
#   scripts/sentinel.sh scenario [--speed 3] [--manual-expert]   replay the 30 member reports over HTTP
#   scripts/sentinel.sh evaluate      offline engine evaluation on the scenario (no servers needed)
#   scripts/sentinel.sh attack        replay / tamper / rogue-certificate attempts (all must be refused)
#   scripts/sentinel.sh benchmark [--with-model]   masking, encryption and assessment benchmarks -> docs/BENCHMARKS.md
#   scripts/sentinel.sh reset         stop the hub and wipe its state (reports, campaigns, stored evidence)
#   scripts/sentinel.sh hub|desk      run one component in the foreground
#   scripts/sentinel.sh model-setup   once: create .venv-model (Python 3.10-3.13) with torch/transformers/peft
#   scripts/sentinel.sh model         Apertus 8B + TCS fine-tune server, foreground (port 8090)
#   scripts/sentinel.sh model-start   same, in the background (log var/logs/model.log);  model-stop stops it
# The member web app is served by the same hub; open it with scripts/member.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
PY="${PYTHON:-$ROOT/.venv/bin/python}"
[[ -x "$PY" ]] || PY="$(command -v python3)"
RUN="$ROOT/var/run"; LOGS="$ROOT/var/logs"
mkdir -p "$RUN" "$LOGS"

running() { [[ -f "$RUN/hub.pid" ]] && kill -0 "$(cat "$RUN/hub.pid")" 2>/dev/null; }
require_pki() {
  [[ -f certificates/issued/tcs-desk/cert.pem && -f certificates/issued/sentinel-hub/cert.pem ]] || "$PY" scripts/pki.py bootstrap
}
member_url() { "$PY" -c "from core.config import get_settings as g; print(g().member_public_url)"; }
healthy() { curl -fsSk "$(member_url)/health" 2>/dev/null | grep -q tcs-digital-assistance; }
start_hub() {
  require_pki
  if healthy; then echo "  hub already running: $(member_url)"; return; fi
  if running; then
    echo "  stale hub process $(cat "$RUN/hub.pid") (not answering as v2) - stopping it"
    kill "$(cat "$RUN/hub.pid")" 2>/dev/null || true; sleep 1
  fi
  for port in 8080 8443; do
    pids="$(lsof -t -nP -iTCP:$port -sTCP:LISTEN 2>/dev/null || true)"
    if [[ -n "$pids" ]]; then
      echo "  port $port is held by another process ($(ps -o command= -p ${pids%%$'\n'*} | cut -c1-80))."
      echo "  Stop it (e.g. an old v1 hub: pkill -f hub.server) and run this again."; exit 1
    fi
  done
  nohup "$PY" -m hub.server >>"$LOGS/hub.log" 2>&1 &
  echo $! > "$RUN/hub.pid"
  for _ in $(seq 1 60); do healthy && break; sleep 0.25; done
  if ! healthy; then echo "  hub did not come up - last lines of var/logs/hub.log:"; tail -n 20 "$LOGS/hub.log"; exit 1; fi
  echo "  hub started (pid $(cat "$RUN/hub.pid"), log var/logs/hub.log)"
  echo "  member app:  $(member_url)"
}

MPY="$ROOT/.venv-model/bin/python"
model_running() { [[ -f "$RUN/model.pid" ]] && kill -0 "$(cat "$RUN/model.pid")" 2>/dev/null; }
model_ready() { curl -fsS "http://127.0.0.1:${MODEL_PORT:-8090}/health" 2>/dev/null | grep -q '"ok"'; }
need_model_env() {
  [[ -x "$MPY" ]] || { echo "  No model environment yet: run 'scripts/sentinel.sh model-setup' first."; exit 1; }
  [[ -f apertus-8b/config.json ]] || [[ -n "${APERTUS_BASE:-}" ]] || {
    echo "  Base model missing. Download once:  hf download swiss-ai/Apertus-8B-Instruct-2509 --local-dir ./apertus-8b"; exit 1; }
}

case "${1:-up}" in
  up)
    echo "Starting Swiss Sentinel (TCS backend)"
    start_hub
    echo "Opening the TCS Intelligence Desk (closing it leaves the hub running; 'scripts/sentinel.sh down' stops it)"
    exec "$PY" -m app.backend.main ;;
  start) echo "Starting the hub in the background"; start_hub ;;
  down)
    if running; then kill "$(cat "$RUN/hub.pid")"; echo "  hub stopped"; fi
    pkill -f "hub.server" 2>/dev/null && echo "  other hub.server processes stopped" || true
    rm -f "$RUN"/hub.pid ;;
  status)
    if running; then echo "  hub: running (pid $(cat "$RUN/hub.pid"))"; else echo "  hub: stopped"; fi
    echo "  member app: $(member_url)"
    if model_ready; then echo "  model server: ready ($(curl -fsS http://127.0.0.1:${MODEL_PORT:-8090}/health))";
    elif model_running; then echo "  model server: loading (see var/logs/model.log)"; else echo "  model server: stopped (rules only)"; fi ;;
  model-setup)
    for cand in python3.12 python3.13 python3.11 python3.10; do
      if command -v "$cand" >/dev/null; then BASEPY="$(command -v "$cand")"; break; fi
    done
    [[ -n "${BASEPY:-}" ]] || { echo "  Need Python 3.10-3.13 for torch (macOS: brew install python@3.12)"; exit 1; }
    echo "  creating .venv-model with $BASEPY"
    "$BASEPY" -m venv .venv-model
    "$MPY" -m pip install --upgrade pip >/dev/null
    "$MPY" -m pip install -r requirements-model.txt
    if [[ ! -d models/sentinel-threat-lora && -f "$HOME/Downloads/archive/adapter_config.json" ]]; then
      mkdir -p models && cp -R "$HOME/Downloads/archive" models/sentinel-threat-lora
      echo "  copied the TCS adapter to models/sentinel-threat-lora"
    fi
    echo "  done. Start it with: scripts/sentinel.sh model" ;;
  model) shift; need_model_env; exec "$MPY" scripts/serve_model.py "$@" ;;
  model-start)
    shift; need_model_env
    if model_ready; then echo "  model server already running"; exit 0; fi
    nohup "$MPY" scripts/serve_model.py "$@" >>"$LOGS/model.log" 2>&1 &
    echo $! > "$RUN/model.pid"
    echo "  loading Apertus 8B (1-3 min, ~16 GB) - log: var/logs/model.log"
    for _ in $(seq 1 360); do model_ready && break; kill -0 "$(cat "$RUN/model.pid")" 2>/dev/null || break; sleep 1; done
    if model_ready; then echo "  model server ready: $(curl -fsS http://127.0.0.1:${MODEL_PORT:-8090}/health)";
    else echo "  model server not ready - last lines of var/logs/model.log:"; tail -n 20 "$LOGS/model.log"; exit 1; fi ;;
  model-stop)
    if model_running; then kill "$(cat "$RUN/model.pid")"; rm -f "$RUN/model.pid"; echo "  model server stopped"; fi
    pkill -f "scripts/serve_model.py" 2>/dev/null || true ;;
  scenario) shift; exec "$PY" scripts/run_scenario.py "$@" ;;
  evaluate) shift; exec "$PY" scripts/evaluate_scenario.py "$@" ;;
  attack) exec "$PY" scripts/attack_simulation.py ;;
  benchmark) shift; exec "$PY" scripts/benchmark.py "$@" ;;
  reset)
    if running; then kill "$(cat "$RUN/hub.pid")"; rm -f "$RUN/hub.pid"; echo "  hub stopped"; fi
    rm -rf var/sentinel.db var/sentinel.db-wal var/sentinel.db-shm var/evidence var/cache
    echo "Hub state wiped (reports, campaigns, learning, stored evidence)." ;;
  hub) require_pki; exec "$PY" -m hub.server ;;
  desk|dashboard) exec "$PY" -m app.backend.main ;;
  *) sed -n '2,15p' "$0"; exit 1 ;;
esac
