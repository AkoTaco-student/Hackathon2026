#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python scripts/create_demo_data.py
printf '\nSetup complete. Launch the UI with: source .venv/bin/activate && python -m app.backend.main\n'
printf 'Optional MQTT broker: run scripts/init_mqtt_dev.sh, then docker compose up -d mosquitto.\n'
