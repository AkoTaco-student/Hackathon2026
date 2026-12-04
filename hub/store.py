"""SQLite persistence (single hub process, WAL).

Stored: sanitised report text, signals, fingerprints, assessments, campaign
state, expert decisions and what the system learned from them. NOT stored:
member images (only consented evidence, encrypted to the Desk key, with an
expiry), raw unmasked text, member identities.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE, member_key TEXT NOT NULL,
    lang TEXT NOT NULL, created_at TEXT NOT NULL, last_seen TEXT NOT NULL, simulated INTEGER NOT NULL DEFAULT 0);

CREATE TABLE IF NOT EXISTS reports (
    report_id TEXT PRIMARY KEY, session_id TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    status TEXT NOT NULL, channel TEXT, language TEXT, campaign_id TEXT, consent INTEGER NOT NULL DEFAULT 0,
    risk INTEGER, band TEXT, data_json TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_reports_created ON reports(created_at);
CREATE INDEX IF NOT EXISTS idx_reports_campaign ON reports(campaign_id);

CREATE TABLE IF NOT EXISTS report_indicators (
    report_id TEXT NOT NULL, kind TEXT NOT NULL, value TEXT NOT NULL, display TEXT,
    PRIMARY KEY (report_id, kind, value));
CREATE INDEX IF NOT EXISTS idx_ri_value ON report_indicators(kind, value);

CREATE TABLE IF NOT EXISTS campaigns (
    campaign_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, level TEXT NOT NULL,
    lure TEXT, data_json TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS indicator_reputation (
    kind TEXT NOT NULL, value TEXT NOT NULL, label TEXT NOT NULL, source TEXT NOT NULL, ref TEXT,
    created_at TEXT NOT NULL, PRIMARY KEY (kind, value));

CREATE TABLE IF NOT EXISTS learned_rules (
    rule_id TEXT PRIMARY KEY, pattern TEXT NOT NULL, label TEXT NOT NULL, strength REAL, damping REAL,
    source_report TEXT, note TEXT, created_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);

CREATE TABLE IF NOT EXISTS learning_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
    detail_json TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, report_id TEXT NOT NULL, role TEXT NOT NULL, body_json TEXT NOT NULL,
    created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_messages_report ON messages(report_id, id);

CREATE TABLE IF NOT EXISTS evidence (
    report_id TEXT PRIMARY KEY, path TEXT NOT NULL, sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL,
    meta_json TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, subject TEXT NOT NULL, agent TEXT NOT NULL, status TEXT NOT NULL,
    result_json TEXT NOT NULL, steps_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_agent_subject ON agent_runs(subject, id);

CREATE TABLE IF NOT EXISTS nonces (
    scope TEXT NOT NULL, nonce TEXT NOT NULL, seen_at TEXT NOT NULL, PRIMARY KEY (scope, nonce));

CREATE TABLE IF NOT EXISTS rejections (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, interface TEXT NOT NULL, who TEXT, reason TEXT NOT NULL);
"""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(value: datetime | None = None) -> str:
    return (value or utcnow()).astimezone(timezone.utc).isoformat()


class Store:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SCHEMA)

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self._conn
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def q(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ---------------------------------------------------------------- sessions
    def add_session(self, session_id: str, token_hash: str, member_key: str, lang: str, simulated: bool) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO sessions VALUES(?,?,?,?,?,?,?)",
                      (session_id, token_hash, member_key, lang, iso(), iso(), int(simulated)))

    def session_by_token(self, token_hash: str) -> dict | None:
        rows = self.q("SELECT * FROM sessions WHERE token_hash=?", (token_hash,))
        if not rows:
            return None
        with self.tx() as c:
            c.execute("UPDATE sessions SET last_seen=? WHERE session_id=?", (iso(), rows[0]["session_id"]))
        return dict(rows[0])

    def session(self, session_id: str) -> dict | None:
        rows = self.q("SELECT * FROM sessions WHERE session_id=?", (session_id,))
        return dict(rows[0]) if rows else None

    def set_session_lang(self, session_id: str, lang: str) -> None:
        with self.tx() as c:
            c.execute("UPDATE sessions SET lang=? WHERE session_id=?", (lang, session_id))

    # ---------------------------------------------------------------- reports
    def save_report(self, report: dict[str, Any]) -> None:
        assessment = report.get("assessment") or {}
        with self.tx() as c:
            c.execute(
                "INSERT INTO reports(report_id, session_id, created_at, updated_at, status, channel, language, campaign_id, consent, risk, band, data_json)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(report_id) DO UPDATE SET updated_at=excluded.updated_at,"
                " status=excluded.status, campaign_id=excluded.campaign_id, risk=excluded.risk, band=excluded.band, data_json=excluded.data_json",
                (report["report_id"], report.get("session_id"), report["created_at"], iso(), report["status"],
                 report.get("channel"), report.get("language"), report.get("campaign_id"), int(report.get("consent", False)),
                 assessment.get("risk_percent"), assessment.get("band"), json.dumps(report)))
            for item in report.get("signals", {}).get("indicators", []):
                c.execute("INSERT OR IGNORE INTO report_indicators VALUES(?,?,?,?)",
                          (report["report_id"], item["type"], item["value"], item.get("display")))

    def report(self, report_id: str) -> dict | None:
        rows = self.q("SELECT data_json FROM reports WHERE report_id=?", (report_id,))
        return json.loads(rows[0]["data_json"]) if rows else None

    def reports(self, limit: int = 300, where: str = "", params: tuple = ()) -> list[dict]:
        rows = self.q(f"SELECT data_json FROM reports {where} ORDER BY created_at DESC LIMIT ?", params + (limit,))
        return [json.loads(row["data_json"]) for row in rows]

    def reports_with_indicator(self, kind: str, value: str) -> list[str]:
        return [r["report_id"] for r in self.q("SELECT report_id FROM report_indicators WHERE kind=? AND value=?", (kind, value))]

    def count_reports(self, since: datetime | None = None) -> int:
        if since:
            return int(self.q("SELECT COUNT(*) n FROM reports WHERE created_at>=?", (iso(since),))[0]["n"])
        return int(self.q("SELECT COUNT(*) n FROM reports")[0]["n"])

    # ---------------------------------------------------------------- campaigns
    def save_campaign(self, campaign: dict[str, Any]) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO campaigns VALUES(?,?,?,?,?,?) ON CONFLICT(campaign_id) DO UPDATE SET "
                      "updated_at=excluded.updated_at, level=excluded.level, lure=excluded.lure, data_json=excluded.data_json",
                      (campaign["campaign_id"], campaign["created_at"], iso(), campaign["level"], campaign.get("lure"),
                       json.dumps(campaign)))

    def campaign(self, campaign_id: str | None) -> dict | None:
        if not campaign_id:
            return None
        rows = self.q("SELECT data_json FROM campaigns WHERE campaign_id=?", (campaign_id,))
        return json.loads(rows[0]["data_json"]) if rows else None

    def campaigns(self, since: datetime | None = None) -> list[dict]:
        if since:
            rows = self.q("SELECT data_json FROM campaigns WHERE updated_at>=? ORDER BY updated_at DESC", (iso(since),))
        else:
            rows = self.q("SELECT data_json FROM campaigns ORDER BY updated_at DESC")
        return [json.loads(row["data_json"]) for row in rows]

    # ---------------------------------------------------------------- knowledge
    def set_reputation(self, kind: str, value: str, label: str, source: str, ref: str | None) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO indicator_reputation VALUES(?,?,?,?,?,?) ON CONFLICT(kind, value) DO UPDATE SET "
                      "label=excluded.label, source=excluded.source, ref=excluded.ref, created_at=excluded.created_at",
                      (kind, value, label, source, ref, iso()))

    def reputation(self, kind: str, value: str) -> dict | None:
        rows = self.q("SELECT * FROM indicator_reputation WHERE kind=? AND value=?", (kind, value))
        return dict(rows[0]) if rows else None

    def reputations(self) -> list[dict]:
        return [dict(r) for r in self.q("SELECT * FROM indicator_reputation ORDER BY created_at DESC")]

    def add_rule(self, rule: dict[str, Any]) -> None:
        with self.tx() as c:
            c.execute("UPDATE learned_rules SET active=0 WHERE pattern=?", (rule["pattern"],))
            c.execute("INSERT INTO learned_rules VALUES(?,?,?,?,?,?,?,?,1)",
                      (rule["rule_id"], rule["pattern"], rule["label"], rule.get("strength"), rule.get("damping"),
                       rule.get("source_report"), rule.get("note"), iso()))

    def rules_for(self, pattern: str) -> list[dict]:
        return [dict(r) for r in self.q("SELECT * FROM learned_rules WHERE pattern=? AND active=1", (pattern,))]

    def rules(self) -> list[dict]:
        return [dict(r) for r in self.q("SELECT * FROM learned_rules ORDER BY created_at DESC")]

    def log(self, actor: str, action: str, detail: dict[str, Any]) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO learning_log(at, actor, action, detail_json) VALUES(?,?,?,?)",
                      (iso(), actor, action, json.dumps(detail)))

    def learning_log(self, limit: int = 60) -> list[dict]:
        rows = self.q("SELECT * FROM learning_log ORDER BY id DESC LIMIT ?", (limit,))
        return [{"at": r["at"], "actor": r["actor"], "action": r["action"], **json.loads(r["detail_json"])} for r in rows]

    # ---------------------------------------------------------------- messages
    def add_message(self, report_id: str, role: str, body: dict[str, Any]) -> dict:
        created = iso()
        with self.tx() as c:
            cur = c.execute("INSERT INTO messages(report_id, role, body_json, created_at) VALUES(?,?,?,?)",
                            (report_id, role, json.dumps(body), created))
        return {"id": cur.lastrowid, "report_id": report_id, "role": role, "created_at": created, **body}

    def messages(self, report_id: str) -> list[dict]:
        rows = self.q("SELECT * FROM messages WHERE report_id=? ORDER BY id", (report_id,))
        return [{"id": r["id"], "role": r["role"], "created_at": r["created_at"], **json.loads(r["body_json"])} for r in rows]

    # ---------------------------------------------------------------- evidence (consented, Desk-key ciphertext)
    def add_evidence(self, report_id: str, path: str, sha256: str, size: int, meta: dict, retention_days: int) -> None:
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO evidence VALUES(?,?,?,?,?,?,?)",
                      (report_id, path, sha256, size, json.dumps(meta), iso(), iso(utcnow() + timedelta(days=retention_days))))

    def evidence(self, report_id: str) -> dict | None:
        rows = self.q("SELECT * FROM evidence WHERE report_id=?", (report_id,))
        if not rows:
            return None
        row = dict(rows[0])
        row["meta"] = json.loads(row.pop("meta_json"))
        return row

    def expired_evidence(self) -> list[dict]:
        return [dict(r) for r in self.q("SELECT * FROM evidence WHERE expires_at<?", (iso(),))]

    def delete_evidence(self, report_id: str) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM evidence WHERE report_id=?", (report_id,))

    def evidence_list(self, limit: int = 200) -> list[dict]:
        rows = self.q("SELECT report_id, sha256, size_bytes, meta_json, created_at, expires_at FROM evidence "
                      "ORDER BY created_at DESC LIMIT ?", (limit,))
        out = []
        for row in rows:
            item = dict(row)
            item["meta"] = json.loads(item.pop("meta_json"))
            out.append(item)
        return out

    def evidence_totals(self) -> dict[str, int]:
        row = self.q("SELECT COUNT(*) n, COALESCE(SUM(size_bytes),0) b FROM evidence")[0]
        return {"count": int(row["n"]), "bytes": int(row["b"])}

    # ---------------------------------------------------------------- agents
    def add_agent_run(self, subject: str, agent: str, status: str, result: dict, steps: list[dict]) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO agent_runs(subject, agent, status, result_json, steps_json, created_at) VALUES(?,?,?,?,?,?)",
                      (subject, agent, status, json.dumps(result), json.dumps(steps), iso()))

    def latest_agent_run(self, subject: str, agent: str | None = None) -> dict | None:
        sql = "SELECT * FROM agent_runs WHERE subject=?" + (" AND agent=?" if agent else "") + " ORDER BY id DESC LIMIT 1"
        rows = self.q(sql, (subject, agent) if agent else (subject,))
        if not rows:
            return None
        r = rows[0]
        return {"agent": r["agent"], "status": r["status"], "created_at": r["created_at"],
                "result": json.loads(r["result_json"]), "steps": json.loads(r["steps_json"])}

    # ---------------------------------------------------------------- security
    def use_nonce(self, scope: str, nonce: str, window_seconds: int) -> bool:
        cutoff = iso(utcnow() - timedelta(seconds=2 * window_seconds))
        with self.tx() as c:
            c.execute("DELETE FROM nonces WHERE seen_at<?", (cutoff,))
            try:
                c.execute("INSERT INTO nonces VALUES(?,?,?)", (scope, nonce, iso()))
            except sqlite3.IntegrityError:
                return False
        return True

    def add_rejection(self, interface: str, who: str | None, reason: str) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO rejections(at, interface, who, reason) VALUES(?,?,?,?)", (iso(), interface, who, reason))

    def rejections(self, limit: int = 30) -> list[dict]:
        return [dict(r) for r in self.q("SELECT * FROM rejections ORDER BY id DESC LIMIT ?", (limit,))]

    def rejection_count(self) -> int:
        return int(self.q("SELECT COUNT(*) n FROM rejections")[0]["n"])
