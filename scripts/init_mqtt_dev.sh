#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if ! command -v mosquitto_passwd >/dev/null 2>&1; then
  echo "mosquitto_passwd is required. Install Mosquitto clients/tools first." >&2
  exit 1
fi
mkdir -p var/mosquitto/data
# Let mosquitto_passwd prompt interactively so the secret is not placed in argv.
mosquitto_passwd -c var/mosquitto/passwords sentinel-dev
chmod 644 var/mosquitto/passwords  # local dev only: broker container must be able to read the salted hash file
cat <<'EOF'

Development broker credentials created.
Export these variables in the shell used by publisher/consumer:
  export SENTINEL_MQTT_USERNAME=sentinel-dev
  export SENTINEL_MQTT_PASSWORD='the password you just entered'
Then start the broker:
  docker compose --profile mqtt up -d mosquitto

This broker listens only on localhost, uses one shared development account and is not a multi-tenant security configuration.
EOF
