#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path as _BootstrapPath
sys.path.insert(0, str(_BootstrapPath(__file__).resolve().parents[1]))

import argparse
import json
import os
import ssl
from pathlib import Path

import httpx
import paho.mqtt.client as mqtt


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload evidence over HTTP(S), then publish the event envelope over MQTT")
    parser.add_argument("package_dir", type=Path)
    parser.add_argument("--evidence-url", default=os.getenv("SENTINEL_EVIDENCE_URL", "http://127.0.0.1:8080"))
    parser.add_argument("--mqtt-host", default=os.getenv("SENTINEL_MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--mqtt-port", type=int, default=int(os.getenv("SENTINEL_MQTT_PORT", "1883")))
    parser.add_argument("--username", default=os.getenv("SENTINEL_MQTT_USERNAME", ""))
    parser.add_argument("--password", default=os.getenv("SENTINEL_MQTT_PASSWORD", ""))
    parser.add_argument("--ca", default=os.getenv("SENTINEL_MQTT_CA", ""))
    parser.add_argument("--cert", default=os.getenv("SENTINEL_MQTT_CERT", ""))
    parser.add_argument("--key", default=os.getenv("SENTINEL_MQTT_KEY", ""))
    args = parser.parse_args()

    package_dir = args.package_dir.resolve()
    manifest = json.loads((package_dir / "manifest.json").read_text(encoding="utf-8"))
    event = json.loads((package_dir / "event.json").read_text(encoding="utf-8"))
    org_id, event_id = event["organisation_id"], event["event_id"]
    if event_id != manifest.get("event_id") or org_id != manifest.get("organisation_id"):
        raise ValueError("event.json and manifest.json do not describe the same event/organisation")
    manifest_ids = {item["attachment_id"] for item in manifest.get("attachments", [])}
    event_ids = {item["attachment_id"] for item in event.get("attachments", [])}
    if manifest_ids != event_ids:
        raise ValueError("event.json attachment references do not match manifest.json")

    # Bulk/binary evidence travels over HTTP(S), not through a large MQTT payload.
    # In production the URL must be HTTPS and protected by the organisation's
    # mTLS/OIDC policy; the local dev URL intentionally has no auth.
    uploaded_refs = []
    with httpx.Client(timeout=180.0) as http:
        for attachment in manifest["attachments"]:
            path = (package_dir / attachment["relative_path"]).resolve()
            if not path.is_relative_to(package_dir) or not path.is_file():
                raise ValueError(f"Invalid attachment path in package manifest: {attachment['relative_path']}")
            with path.open("rb") as handle:
                response = http.post(
                    f"{args.evidence_url.rstrip('/')}/api/v1/evidence",
                    data={"organisation_id": org_id, "event_id": event_id, "attachment_id": attachment["attachment_id"]},
                    files={"file": (attachment["file_name"], handle, "application/octet-stream")},
                )
            response.raise_for_status()
            stored = response.json()
            if stored["sha256"] != attachment["sha256"]:
                raise RuntimeError(f"Evidence integrity check failed for {attachment['attachment_id']}")
            uploaded_refs.append({**attachment, "storage_key": stored["storage_key"]})

    envelope = {
        "envelope_version": "1.0",
        "package_id": manifest["package_id"],
        "event": event,
        "evidence_refs": uploaded_refs,
    }
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"sentinel-{org_id}-publisher", protocol=mqtt.MQTTv5)
    if args.username:
        client.username_pw_set(args.username, args.password)
    if args.ca:
        client.tls_set(ca_certs=args.ca, certfile=args.cert or None, keyfile=args.key or None,
                       cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLS_CLIENT)
        client.tls_insecure_set(False)
    client.connect(args.mqtt_host, args.mqtt_port, keepalive=45)
    client.loop_start()
    topic = f"org/{org_id}/events/{event_id}"
    info = client.publish(topic, json.dumps(envelope, separators=(",", ":")), qos=1, retain=False)
    info.wait_for_publish(timeout=20)
    client.loop_stop()
    client.disconnect()
    if info.rc != mqtt.MQTT_ERR_SUCCESS:
        raise RuntimeError(f"MQTT publish failed with result code {info.rc}")
    print(f"Published {event_id} to {topic}; uploaded {len(uploaded_refs)} evidence attachment(s).")


if __name__ == "__main__":
    main()
