from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import ssl

import paho.mqtt.client as mqtt

from hub.ai_adapter import HostedAIAdapter

LOG = logging.getLogger("sentinel.ai_worker")


def main() -> None:
    parser = argparse.ArgumentParser(description="Optional asynchronous hosted-AI explanation worker")
    parser.add_argument("--host", default=os.getenv("SENTINEL_MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("SENTINEL_MQTT_PORT", "1883")))
    parser.add_argument("--username", default=os.getenv("SENTINEL_MQTT_USERNAME", ""))
    parser.add_argument("--password", default=os.getenv("SENTINEL_MQTT_PASSWORD", ""))
    parser.add_argument("--ca", default=os.getenv("SENTINEL_MQTT_CA", ""))
    parser.add_argument("--cert", default=os.getenv("SENTINEL_MQTT_CERT", ""))
    parser.add_argument("--key", default=os.getenv("SENTINEL_MQTT_KEY", ""))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    adapter = HostedAIAdapter()
    if not adapter.configured:
        LOG.warning("Hosted AI is not configured; worker will report not-configured status and will not make network calls.")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="sentinel-ai-worker", protocol=mqtt.MQTTv5)
    if args.username:
        client.username_pw_set(args.username, args.password)
    if args.ca:
        client.tls_set(ca_certs=args.ca, certfile=args.cert or None, keyfile=args.key or None,
                       cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLS_CLIENT)
        client.tls_insecure_set(False)

    def on_connect(client, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            client.subscribe("hub/analysis/requests/#", qos=1)
            LOG.info("Subscribed to AI analysis requests")

    def on_message(client, userdata, message):
        try:
            task = json.loads(message.payload.decode("utf-8"))
            cluster = task["cluster"]
            result = asyncio.run(adapter.explain_cluster(cluster))
            output = {"cluster_id": cluster["cluster_id"], **result}
            client.publish(f"hub/analysis/results/{cluster['cluster_id']}", json.dumps(output), qos=1)
            for organisation_id in cluster.get("organisation_ids", []):
                client.publish(f"org/{organisation_id}/alerts/{cluster['cluster_id']}/analysis", json.dumps(output), qos=1)
            LOG.info("Analysis task processed: %s (%s)", cluster["cluster_id"], result["status"])
        except Exception as exc:
            LOG.exception("AI analysis request failed (%s)", type(exc).__name__)

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(args.host, args.port, keepalive=45)
    client.loop_forever()


if __name__ == "__main__":
    main()
