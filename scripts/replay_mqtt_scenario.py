#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import paho.mqtt.client as mqtt


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay the three-company synthetic threat scenario through MQTT")
    parser.add_argument("--host", default=os.getenv("SENTINEL_MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("SENTINEL_MQTT_PORT", "1883")))
    parser.add_argument("--username", default=os.getenv("SENTINEL_MQTT_USERNAME", ""))
    parser.add_argument("--password", default=os.getenv("SENTINEL_MQTT_PASSWORD", ""))
    parser.add_argument("--interval", type=float, default=1.5)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    generated = root / "samples" / "generated"
    if not list(generated.glob("*.json")):
        import subprocess, sys
        subprocess.run([sys.executable, str(root / "scripts" / "create_demo_data.py")], cwd=root, check=True)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="sentinel-scenario-replay", protocol=mqtt.MQTTv5)
    if args.username:
        client.username_pw_set(args.username, args.password)
    client.connect(args.host, args.port, keepalive=45)
    client.loop_start()
    for path in sorted(generated.glob("*.json")):
        event = json.loads(path.read_text(encoding="utf-8"))
        topic = f"org/{event['organisation_id']}/events/{event['event_id']}"
        info = client.publish(topic, json.dumps({"envelope_version":"1.0", "event":event, "evidence_refs":[]}), qos=1)
        info.wait_for_publish(timeout=15)
        print(f"Published {event['event_id']} from {event['organisation_id']} to {topic}")
        time.sleep(max(0.0, args.interval))
    client.loop_stop()
    client.disconnect()


if __name__ == "__main__":
    main()
