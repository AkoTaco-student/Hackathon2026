#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path as _BootstrapPath
sys.path.insert(0, str(_BootstrapPath(__file__).resolve().parents[1]))

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from client.parser import normalise_record

BASE = datetime(2026, 12, 4, 10, 4, tzinfo=timezone.utc)
SHARED_DOMAIN = "secure-login-check.example"

records = [
    ("alpine-tools", 0, "high", "203.0.113.44", "Firewall blocked outbound HTTPS to an unfamiliar authentication domain."),
    ("lacustre-legal", 7, "medium", "203.0.113.44", "Several endpoints attempted to resolve an unfamiliar authentication domain."),
    ("romandie-medical", 12, "high", "203.0.113.44", "Endpoint telemetry observed a TLS session to the same external address."),
]

out = Path("samples/generated")
out.mkdir(parents=True, exist_ok=True)
for org, minute, severity, ip, summary in records:
    event = normalise_record({
        "event_id": f"evt-demo-{org}",
        "timestamp": (BASE + timedelta(minutes=minute)).isoformat(),
        "source": "endpoint_sensor" if minute else "firewall",
        "type": "suspicious_outbound_connection",
        "severity": severity,
        "confidence": 0.83 if severity == "high" else 0.69,
        "summary": summary,
        "indicators": [
            {"type": "domain", "value": SHARED_DOMAIN, "confidence": 0.91},
            {"type": "ipv4", "value": ip, "confidence": 0.72},
        ],
    }, org)
    (out / f"{org}.json").write_text(json.dumps(event.as_public_dict(), indent=2), encoding="utf-8")
print(f"Wrote {len(records)} synthetic events to {out}")
