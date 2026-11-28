from __future__ import annotations

import argparse
import json
import logging
import os
import ssl
from pathlib import Path

import paho.mqtt.client as mqtt

from core.schema import SecurityEvent
from hub.engine import HubEngine
from hub.store import EventStore

LOG = logging.getLogger("sentinel.mqtt_consumer")


def make_client(args: argparse.Namespace, engine: HubEngine) -> mqtt.Client:
    announced_clusters: set[str] = set()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=args.client_id, protocol=mqtt.MQTTv5)
    if args.username:
        client.username_pw_set(args.username, args.password)
    if args.ca:
        client.tls_set(
            ca_certs=args.ca,
            certfile=args.cert,
            keyfile=args.key,
            cert_reqs=ssl.CERT_REQUIRED,
            tls_version=ssl.PROTOCOL_TLS_CLIENT,
        )
        client.tls_insecure_set(False)

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            LOG.error("MQTT connection rejected: %s", reason_code)
            return
        LOG.info("Connected to broker; subscribing to organisation event topics")
        client.subscribe("org/+/events/#", qos=1)

    def on_message(client, userdata, message):
        try:
            envelope = json.loads(message.payload.decode("utf-8"))
            event = SecurityEvent.model_validate(envelope["event"])
            topic_org = message.topic.split("/")[1]
            if topic_org != event.organisation_id:
                raise ValueError("Organisation in topic does not match event payload")
            clusters = engine.ingest(event)
            LOG.info("Accepted %s from %s; active correlations=%d", event.event_id, topic_org, len(clusters))
            for cluster in clusters[:3]:
                if cluster["cluster_id"] in announced_clusters:
                    continue
                announced_clusters.add(cluster["cluster_id"])
                LOG.warning("CORRELATION %s score=%s organisations=%s", cluster["cluster_id"], cluster["priority_score"], cluster["organisation_count"])
                alert = {"type": "collective_warning", "cluster": cluster, "requires_analyst_review": True}
                for organisation_id in cluster["organisation_ids"]:
                    client.publish(
                        f"org/{organisation_id}/alerts/{cluster['cluster_id']}",
                        json.dumps(alert), qos=1, retain=False,
                    )
                # Hosted model work is put on a separate topic; event ingestion
                # never waits for an LLM response.
                client.publish(
                    f"hub/analysis/requests/{cluster['cluster_id']}",
                    json.dumps({"cluster": cluster}), qos=1, retain=False,
                )
        except Exception as exc:
            LOG.exception("Rejected invalid event message (%s)", type(exc).__name__)

    client.on_connect = on_connect
    client.on_message = on_message
    return client


def main() -> None:
    parser = argparse.ArgumentParser(description="Swiss Sentinel MQTT event consumer")
    parser.add_argument("--host", default=os.getenv("SENTINEL_MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("SENTINEL_MQTT_PORT", "1883")))
    parser.add_argument("--username", default=os.getenv("SENTINEL_MQTT_USERNAME", ""))
    parser.add_argument("--password", default=os.getenv("SENTINEL_MQTT_PASSWORD", ""))
    parser.add_argument("--ca", default=os.getenv("SENTINEL_MQTT_CA", ""))
    parser.add_argument("--cert", default=os.getenv("SENTINEL_MQTT_CERT", ""))
    parser.add_argument("--key", default=os.getenv("SENTINEL_MQTT_KEY", ""))
    parser.add_argument("--client-id", default="sentinel-hub-consumer")
    parser.add_argument("--db", default=os.getenv("SENTINEL_DB", "var/sentinel.db"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    engine = HubEngine(EventStore(Path(args.db)))
    client = make_client(args, engine)
    client.connect(args.host, args.port, keepalive=45)
    client.loop_forever()


if __name__ == "__main__":
    main()
