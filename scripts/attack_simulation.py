#!/usr/bin/env python3
"""Attack simulation against the running hub: every attempt must be refused.

Member API: replayed envelope, tampered ciphertext, envelope for the wrong key,
stale timestamp, evidence readable by the hub, another member's report.
Desk API: no client certificate, certificate from a rogue CA, valid certificate
but unsigned request, replayed signed request, member key posing as the Desk.

Rejections show up live on the Desk's Security page.

    python scripts/attack_simulation.py
"""
from __future__ import annotations

import base64
import datetime as dt
import http.client
import json
import secrets
import ssl
import sys
import tempfile
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402

from core.config import get_settings  # noqa: E402
from encryption.evidence_crypto import Recipient, encrypt_bytes, public_key_raw_b64  # noqa: E402
from encryption.identity import load_identity  # noqa: E402
from encryption.signing import sign_request  # noqa: E402
from simulation.member_client import MemberAPIError, MemberClient  # noqa: E402

GREEN, RED, RESET = "\033[32m", "\033[31m", "\033[0m"
results: list[tuple[str, bool, str]] = []


def expect_refused(name: str, fn) -> None:
    try:
        outcome = fn()
    except (MemberAPIError, ssl.SSLError, ConnectionError, OSError, http.client.HTTPException) as exc:
        detail = str(exc).splitlines()[0][:110]
        results.append((name, True, detail))
        print(f"{GREEN}REFUSED{RESET}  {name}: {detail}")
        return
    if isinstance(outcome, int) and outcome >= 400:
        results.append((name, True, f"HTTP {outcome}"))
        print(f"{GREEN}REFUSED{RESET}  {name}: HTTP {outcome}")
    else:
        results.append((name, False, str(outcome)[:110]))
        print(f"{RED}ACCEPTED{RESET} {name}: {outcome}")


def rogue_identity(directory: Path) -> tuple[Path, Path]:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "tcs-desk")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(minutes=1))
            .not_valid_after(now + dt.timedelta(days=1)).sign(key, hashes.SHA256()))
    cert_path, key_path = directory / "rogue.pem", directory / "rogue.key"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return cert_path, key_path


def desk_request(context: ssl.SSLContext, path: str, headers: dict | None = None) -> int:
    settings = get_settings()
    url = urllib.parse.urlsplit(settings.desk_url)
    conn = http.client.HTTPSConnection(url.hostname, url.port or 443, context=context, timeout=10)
    try:
        conn.request("GET", path, headers=headers or {})
        response = conn.getresponse()
        response.read()
        return response.status
    finally:
        conn.close()


def main() -> int:
    settings = get_settings()
    base = settings.member_public_url
    print(f"Member API {base} · Desk API {settings.desk_url}\n")

    # ------------------------------------------------------------------ member side
    alice = MemberClient(base, lang="en").start()
    mallory = MemberClient(base, lang="en").start()
    body = alice.build_submission(text="Attack-simulation baseline: pay CHF 2.95 at https://post-ch-test.example", channel="sms")
    report_id = alice.post_raw("/api/member/reports", body)["report_id"]
    print(f"baseline report accepted: {report_id}")

    expect_refused("replay the same sealed submission", lambda: alice.post_raw("/api/member/reports", body))

    def tampered():
        b = alice.build_submission(text="tamper me", channel="sms")
        blob = bytearray(base64.b64decode(b["analysis"]))
        blob[-5] ^= 0x01
        b["analysis"] = base64.b64encode(bytes(blob)).decode()
        return alice.post_raw("/api/member/reports", b)
    expect_refused("flip one bit of the ciphertext", tampered)

    def wrong_key():
        rogue = ec.generate_private_key(ec.SECP256R1())
        payload = {"text": "hello", "nonce": secrets.token_hex(16), "ts": dt.datetime.now(dt.timezone.utc).isoformat()}
        blob = encrypt_bytes(json.dumps(payload).encode(), [Recipient.from_raw_p256("sentinel-hub", public_key_raw_b64(rogue.public_key()))],
                             "application/json")
        return alice.post_raw("/api/member/reports", {"analysis": base64.b64encode(blob).decode()})
    expect_refused("envelope sealed to an attacker's key", wrong_key)

    def stale():
        payload = {"text": "old", "nonce": secrets.token_hex(16),
                   "ts": (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)).isoformat()}
        return alice.post_raw("/api/member/reports", {"analysis": alice.seal(payload, fresh=False)})
    expect_refused("submission with a 2-hour-old timestamp", stale)

    def evidence_for_hub():
        b = alice.build_submission(text="evidence test", channel="sms")
        hub = alice.config["keys"]["hub"]
        b["evidence"] = base64.b64encode(encrypt_bytes(b"\x89PNG fake", [Recipient.from_raw_p256(hub["cn"], hub["raw"])], "image/png")).decode()
        b["consent"] = True
        return alice.post_raw("/api/member/reports", b)
    expect_refused("evidence the hub itself could decrypt", evidence_for_hub)

    expect_refused("another member posts on Alice's report", lambda: mallory.feedback(report_id, "wrong_assessment"))

    # ------------------------------------------------------------------ desk side
    desk = load_identity(settings.desk_identity, settings)
    no_cert = ssl.create_default_context(cafile=str(desk.ca_path))
    expect_refused("Desk API without a client certificate", lambda: desk_request(no_cert, "/api/v1/desk/snapshot"))

    with tempfile.TemporaryDirectory() as tmp:
        cert_path, key_path = rogue_identity(Path(tmp))
        rogue = ssl.create_default_context(cafile=str(desk.ca_path))
        rogue.load_cert_chain(str(cert_path), str(key_path))
        expect_refused("Desk API with a self-made 'tcs-desk' certificate", lambda: desk_request(rogue, "/api/v1/desk/snapshot"))

    from encryption.identity import client_ssl_context
    valid = client_ssl_context(desk)
    expect_refused("valid certificate, unsigned request", lambda: desk_request(valid, "/api/v1/desk/snapshot"))
    headers = sign_request(desk, "GET", "/api/v1/desk/snapshot")
    first = desk_request(valid, "/api/v1/desk/snapshot", headers)
    print(f"signed request accepted: HTTP {first}")
    expect_refused("replay the same signed Desk request", lambda: desk_request(valid, "/api/v1/desk/snapshot", headers))
    hub_identity = load_identity(settings.hub_identity, settings)
    expect_refused("hub service key posing as the Desk (wrong identity)",
                   lambda: desk_request(client_ssl_context(hub_identity), "/api/v1/desk/snapshot",
                                        sign_request(hub_identity, "GET", "/api/v1/desk/snapshot")))

    refused = sum(ok for _, ok, _ in results)
    print(f"\n{refused}/{len(results)} attacks refused")
    return 0 if refused == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
