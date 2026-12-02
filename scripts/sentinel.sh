Sentinel
 · SH
#!/usr/bin/env bash
# Swiss Sentinel – TCS backend (hub + TCS Intelligence Desk).
#   scripts/sentinel.sh up            hub in the background, TCS Intelligence Desk in front
#   scripts/sentinel.sh start         hub only, in the background (no Desk window)
#   scripts/sentinel.sh down          stop the hub
#   scripts/sentinel.sh status        show service state and URLs
#   scripts/sentinel.sh scenario [--speed 3] [--manual-expert]   replay the 30 member reports over HTTP
#   scripts/sentinel.sh evaluate      offline engine evaluation on the scenario (no servers needed)
#   scripts/sentinel.sh attack        replay / tamper / rogue-certificate attempts (all must be refused)
#   scripts/sentinel.sh reset         stop the hub and wipe its state (reports, campaigns, stored evidence)
#   scripts/sentinel.sh hub|desk      run one component in the foreground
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
    rm -f "$RUN"/*.pid ;;
  status)
    if running; then echo "  hub: running (pid $(cat "$RUN/hub.pid"))"; else echo "  hub: stopped"; fi
    echo "  member app: $(member_url)" ;;
  scenario) shift; exec "$PY" scripts/run_scenario.py "$@" ;;
  evaluate) shift; exec "$PY" scripts/evaluate_scenario.py "$@" ;;
  attack) exec "$PY" scripts/attack_simulation.py ;;
  reset)
    if running; then kill "$(cat "$RUN/hub.pid")"; rm -f "$RUN/hub.pid"; echo "  hub stopped"; fi
    rm -rf var/sentinel.db var/sentinel.db-wal var/sentinel.db-shm var/evidence var/cache
    echo "Hub state wiped (reports, campaigns, learning, stored evidence)." ;;
  hub) require_pki; exec "$PY" -m hub.server ;;
  desk|dashboard) exec "$PY" -m app.backend.main ;;
  *) sed -n '2,11p' "$0"; exit 1 ;;
esac