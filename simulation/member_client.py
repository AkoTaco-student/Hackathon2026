"""Python twin of the member web app: same session key, same two envelopes, same HTTP API.

Used by the scenario runner, the attack simulation and the tests, so the demo
traffic is indistinguishable from a real browser submission.
"""
from __future__ import annotations

import base64
import datetime as dt
import http.client
import json
import secrets
import threading
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Callable

from cryptography.hazmat.primitives.asymmetric import ec

from encryption.evidence_crypto import Recipient, decrypt_with_key, encrypt_bytes, public_key_raw_b64

MEMBER_CN = "member-session"


class MemberAPIError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"HTTP {status}: {message}")
        self.status = status


@dataclass
class MemberClient:
    base_url: str = "http://localhost:8080"
    lang: str = "en"
    simulated: bool = True
    timeout: float = 30.0
    config: dict = field(default_factory=dict)
    token: str | None = None
    session_id: str | None = None
    private_key: ec.EllipticCurvePrivateKey | None = None

    # ------------------------------------------------------------------ http
    def _conn(self, timeout: float | None = None) -> http.client.HTTPConnection:
        u = urllib.parse.urlsplit(self.base_url)
        cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
        kwargs = {}
        if u.scheme == "https":
            import ssl
            kwargs["context"] = ssl._create_unverified_context()  # demo self-signed CA; payloads are encrypted at the application layer anyway
        return cls(u.hostname or "localhost", u.port or (443 if u.scheme == "https" else 80), timeout=timeout or self.timeout, **kwargs)

    def _call(self, method: str, path: str, payload: Any = None) -> Any:
        body = None if payload is None else json.dumps(payload).encode()
        headers = {"Content-Type": "application/json"} if body is not None else {}
        if self.token:
            headers["X-Session-Token"] = self.token
        conn = self._conn()
        try:
            conn.request(method, path, body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
        finally:
            conn.close()
        if resp.status >= 400:
            try:
                message = json.loads(data).get("error", "")
            except Exception:  # noqa: BLE001
                message = data[:200].decode("utf-8", "replace")
            raise MemberAPIError(resp.status, message)
        return json.loads(data) if data else None

    # ------------------------------------------------------------------ session
    def start(self) -> "MemberClient":
        self.config = self._call("GET", "/api/member/config")
        self.private_key = ec.generate_private_key(ec.SECP256R1())
        result = self._call("POST", "/api/member/session", {"public_key": public_key_raw_b64(self.private_key.public_key()),
                                                             "lang": self.lang, "simulated": self.simulated})
        self.token, self.session_id = result["token"], result["session_id"]
        return self

    def _recipient(self, role: str) -> Recipient:
        key = self.config["keys"][role]
        return Recipient.from_raw_p256(key["cn"], key["raw"])

    def seal(self, payload: dict, role: str = "hub", fresh: bool = True) -> str:
        if fresh:
            payload = {**payload, "nonce": secrets.token_hex(16),
                       "ts": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")}
        blob = encrypt_bytes(json.dumps(payload).encode(), [self._recipient(role)], "application/json")
        return base64.b64encode(blob).decode()

    def open(self, sealed_b64: str) -> dict:
        plaintext, _ = decrypt_with_key(base64.b64decode(sealed_b64), MEMBER_CN, self.private_key)
        return json.loads(plaintext)

    # ------------------------------------------------------------------ actions
    def build_submission(self, text: str = "", link: str = "", channel: str = "sms", image: dict | None = None,
                         image_bytes: bytes | None = None, consent: bool = False, scenario_ref: str | None = None,
                         evidence_bytes: bytes | None = None) -> dict:
        payload = {"text": text, "link": link, "channel": channel, "ui_lang": self.lang}
        if image and image_bytes is not None:
            payload["image"] = {**image, "b64": base64.b64encode(image_bytes).decode()}
        body = {"analysis": self.seal(payload), "consent": bool(consent and image_bytes), "scenario_ref": scenario_ref}
        if consent and image_bytes is not None:
            # the stored expert copy is the smaller evidence encoding when given (same policy as the browser)
            evidence = encrypt_bytes(evidence_bytes or image_bytes, [self._recipient("desk")], image.get("codec", "image/webp") if image else "image/webp")
            body["evidence"] = base64.b64encode(evidence).decode()
        return body

    def submit(self, **kwargs) -> str:
        return self._call("POST", "/api/member/reports", self.build_submission(**kwargs))["report_id"]

    def post_raw(self, path: str, body: dict) -> Any:
        return self._call("POST", path, body)

    def message(self, report_id: str, text: str) -> None:
        self._call("POST", f"/api/member/reports/{report_id}/messages", {"sealed": self.seal({"text": text})})

    def feedback(self, report_id: str, kind: str, note: str = "") -> None:
        self._call("POST", f"/api/member/reports/{report_id}/feedback", {"sealed": self.seal({"kind": kind, "note": note})})

    def action(self, report_id: str, action: str) -> None:
        """Optional 'What did you do?' answer (anonymous)."""
        self._call("POST", f"/api/member/reports/{report_id}/feedback", {"sealed": self.seal({"kind": "action", "action": action})})

    # ------------------------------------------------------------------ stream
    def listen(self, on_event: Callable[[dict], None], stop: threading.Event) -> threading.Thread:
        def run() -> None:
            while not stop.is_set():
                try:
                    conn = self._conn(timeout=30)
                    conn.request("GET", "/api/member/stream?" + urllib.parse.urlencode({"token": self.token}),
                                 headers={"Accept": "text/event-stream"})
                    resp = conn.getresponse()
                    while not stop.is_set():
                        line = resp.readline()
                        if not line:
                            break
                        text = line.decode().strip()
                        if text.startswith("data:"):
                            outer = json.loads(text[5:])
                            if "sealed" in outer:
                                on_event(self.open(outer["sealed"]))
                    conn.close()
                except (OSError, http.client.HTTPException, ValueError):
                    stop.wait(1)
        thread = threading.Thread(target=run, daemon=True, name=f"member-{self.session_id}")
        thread.start()
        return thread
