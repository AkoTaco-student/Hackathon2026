"""ECDSA signatures for envelopes and Desk API HTTP requests.

Envelope layout (version 2.0)::

    {
      "envelope_version": "2.0",
      "event": {...SecurityEvent...},
      "evidence_refs": [...],
      "security": {
        "alg": "ECDSA-SHA256", "signer": "<cn>", "signed_at": "<iso utc>",
        "nonce": "<hex>", "cert": "<signer certificate PEM>"
      },
      "signature": "<base64 DER signature over canonical JSON of everything except 'signature'>"
    }

The verifier checks: certificate chain to the trusted CA and validity,
certificate CN == ``security.signer``, signature, a timestamp window and
a single-use nonce (the nonce store is injected so the hub can persist it).
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import secrets
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from encryption.identity import Identity
from encryption.pki import PKIError, common_name, verify_issued_by_ca

ENVELOPE_VERSION = "2.0"
ALG = "ECDSA-SHA256"


class SignatureError(RuntimeError):
    """Raised for any envelope/request that fails authentication."""


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _sign(identity: Identity, payload: bytes) -> str:
    signature = identity.private_key.sign(payload, ec.ECDSA(hashes.SHA256()))
    return base64.b64encode(signature).decode("ascii")


def _verify(cert: x509.Certificate, payload: bytes, signature_b64: str) -> None:
    try:
        signature = base64.b64decode(signature_b64, validate=True)
        public_key = cert.public_key()
        if not isinstance(public_key, ec.EllipticCurvePublicKey):
            raise SignatureError("signer key is not an EC key")
        public_key.verify(signature, payload, ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError) as exc:
        raise SignatureError("signature does not verify") from exc


@dataclass
class VerifiedSigner:
    cn: str
    cert: x509.Certificate
    signed_at: dt.datetime
    nonce: str


NonceCheck = Callable[[str, str, dt.datetime], bool]
"""Callable(signer_cn, nonce, signed_at) -> True if nonce is fresh (and records it)."""


def _verify_common(
    security: Mapping[str, Any],
    ca_cert: x509.Certificate,
    replay_window_seconds: int,
    now: dt.datetime | None,
) -> tuple[x509.Certificate, dt.datetime, str]:
    if security.get("alg") != ALG:
        raise SignatureError(f"unsupported signature algorithm {security.get('alg')!r}")
    try:
        cert = x509.load_pem_x509_certificate(str(security.get("cert", "")).encode("ascii"))
    except ValueError as exc:
        raise SignatureError("malformed signer certificate") from exc
    try:
        verify_issued_by_ca(cert, ca_cert, at=now)
        cn = common_name(cert)
    except PKIError as exc:
        raise SignatureError(str(exc)) from exc
    if cn != security.get("signer"):
        raise SignatureError("signer field does not match certificate CN")
    try:
        signed_at = dt.datetime.fromisoformat(str(security.get("signed_at")).replace("Z", "+00:00"))
    except ValueError as exc:
        raise SignatureError("malformed signed_at") from exc
    if signed_at.tzinfo is None:
        raise SignatureError("signed_at must be timezone aware")
    moment = now or _utcnow()
    skew = abs((moment - signed_at).total_seconds())
    if skew > replay_window_seconds:
        raise SignatureError(f"signature timestamp outside replay window ({skew:.0f}s)")
    nonce = str(security.get("nonce", ""))
    if len(nonce) < 16:
        raise SignatureError("nonce missing or too short")
    return cert, signed_at, nonce


# --------------------------------------------------------------------------- envelopes

def sign_envelope(identity: Identity, event: dict, evidence_refs: list[dict], extra: dict | None = None) -> dict:
    envelope: dict[str, Any] = {
        "envelope_version": ENVELOPE_VERSION,
        "event": event,
        "evidence_refs": evidence_refs,
        **(extra or {}),
        "security": {
            "alg": ALG,
            "signer": identity.common_name,
            "signed_at": _utcnow().isoformat(),
            "nonce": secrets.token_hex(16),
            "cert": identity.cert_pem,
        },
    }
    envelope["signature"] = _sign(identity, canonical_json(envelope))
    return envelope


def verify_envelope(
    envelope: Mapping[str, Any],
    ca_cert: x509.Certificate,
    replay_window_seconds: int = 300,
    nonce_check: NonceCheck | None = None,
    now: dt.datetime | None = None,
) -> VerifiedSigner:
    if envelope.get("envelope_version") != ENVELOPE_VERSION:
        raise SignatureError(f"unsupported envelope version {envelope.get('envelope_version')!r}")
    security = envelope.get("security")
    signature = envelope.get("signature")
    if not isinstance(security, Mapping) or not isinstance(signature, str):
        raise SignatureError("envelope is not signed")
    unsigned = {key: value for key, value in envelope.items() if key != "signature"}
    cert, signed_at, nonce = _verify_common(security, ca_cert, replay_window_seconds, now)
    _verify(cert, canonical_json(unsigned), signature)
    # Only consume the nonce once the signature is known to be valid, so a
    # forged message cannot burn a legitimate client's nonce.
    if nonce_check is not None and not nonce_check(common_name(cert), nonce, signed_at):
        raise SignatureError("nonce already used (replay)")
    return VerifiedSigner(cn=common_name(cert), cert=cert, signed_at=signed_at, nonce=nonce)


# --------------------------------------------------------------------------- HTTP requests

HEADER_CERT = "X-Sentinel-Cert"
HEADER_TS = "X-Sentinel-Timestamp"
HEADER_NONCE = "X-Sentinel-Nonce"
HEADER_BODY = "X-Sentinel-Content-SHA256"
HEADER_SIG = "X-Sentinel-Signature"


def _request_material(method: str, target: str, timestamp: str, nonce: str, body_sha256: str) -> bytes:
    return "\n".join([method.upper(), target, timestamp, nonce, body_sha256]).encode("utf-8")


def sign_request(identity: Identity, method: str, target: str, body: bytes | None = None,
                 body_sha256: str | None = None) -> dict[str, str]:
    """Return headers authenticating ``method target`` (path + query) and body hash."""
    digest = body_sha256 or hashlib.sha256(body or b"").hexdigest()
    timestamp = _utcnow().isoformat()
    nonce = secrets.token_hex(16)
    return {
        HEADER_CERT: base64.b64encode(identity.cert_pem.encode("ascii")).decode("ascii"),
        HEADER_TS: timestamp,
        HEADER_NONCE: nonce,
        HEADER_BODY: digest,
        HEADER_SIG: _sign(identity, _request_material(method, target, timestamp, nonce, digest)),
    }


def verify_request(
    headers: Mapping[str, str],
    method: str,
    target: str,
    ca_cert: x509.Certificate,
    replay_window_seconds: int = 300,
    nonce_check: NonceCheck | None = None,
    actual_body_sha256: str | None = None,
) -> VerifiedSigner:
    lowered = {key.lower(): value for key, value in headers.items()}
    try:
        cert_pem = base64.b64decode(lowered[HEADER_CERT.lower()], validate=True).decode("ascii")
        timestamp = lowered[HEADER_TS.lower()]
        nonce = lowered[HEADER_NONCE.lower()]
        body_sha = lowered[HEADER_BODY.lower()]
        signature = lowered[HEADER_SIG.lower()]
    except (KeyError, ValueError) as exc:
        raise SignatureError("missing or malformed authentication headers") from exc
    if actual_body_sha256 is not None and actual_body_sha256 != body_sha:
        raise SignatureError("request body does not match signed content hash")
    try:
        cert = x509.load_pem_x509_certificate(cert_pem.encode("ascii"))
    except ValueError as exc:
        raise SignatureError("malformed signer certificate") from exc
    security = {"alg": ALG, "cert": cert_pem, "signer": common_name(cert), "signed_at": timestamp, "nonce": nonce}
    cert, signed_at, nonce = _verify_common(security, ca_cert, replay_window_seconds, None)
    _verify(cert, _request_material(method, target, timestamp, nonce, body_sha), signature)
    if nonce_check is not None and not nonce_check(common_name(cert), nonce, signed_at):
        raise SignatureError("nonce already used (replay)")
    return VerifiedSigner(cn=common_name(cert), cert=cert, signed_at=signed_at, nonce=nonce)
