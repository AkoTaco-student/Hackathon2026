from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from core.schema import SecurityEvent


class EventStore:
    def __init__(self, db_path: Path = Path("var/sentinel.db")) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.execute("""CREATE TABLE IF NOT EXISTS events (
                event_id TEXT PRIMARY KEY,
                organisation_id TEXT NOT NULL,
                observed_at TEXT NOT NULL,
                received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                severity TEXT NOT NULL,
                event_json TEXT NOT NULL
            )""")
            connection.execute("""CREATE INDEX IF NOT EXISTS idx_events_org_time
                ON events(organisation_id, observed_at)""")
            connection.execute("""CREATE TABLE IF NOT EXISTS incidents (
                cluster_id TEXT PRIMARY KEY,
                priority TEXT NOT NULL,
                score INTEGER NOT NULL,
                incident_json TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")

    def _connect(self):
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def add_event(self, event: SecurityEvent) -> None:
        payload = json.dumps(event.as_public_dict(), sort_keys=True)
        with self._connection() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO events(event_id, organisation_id, observed_at, severity, event_json) VALUES(?,?,?,?,?)",
                (event.event_id, event.organisation_id, event.observed_at.isoformat(), event.severity.value, payload),
            )

    def list_events(self, limit: int = 500) -> list[SecurityEvent]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT event_json FROM events ORDER BY observed_at DESC LIMIT ?", (max(1, min(limit, 5000)),)
            ).fetchall()
        return [SecurityEvent.model_validate(json.loads(row["event_json"])) for row in rows]

    def upsert_incidents(self, incidents: list[dict[str, Any]]) -> None:
        with self._connection() as connection:
            for incident in incidents:
                connection.execute(
                    "INSERT OR REPLACE INTO incidents(cluster_id, priority, score, incident_json, updated_at) VALUES(?,?,?,?,CURRENT_TIMESTAMP)",
                    (incident["cluster_id"], incident["priority"], incident["priority_score"], json.dumps(incident)),
                )

    def list_incidents(self) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute("SELECT incident_json FROM incidents ORDER BY score DESC").fetchall()
        return [json.loads(row["incident_json"]) for row in rows]
