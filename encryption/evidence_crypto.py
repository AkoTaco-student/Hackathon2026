"""Multi-recipient evidence encryption.

File format ``SSEV1``::

    b"SSEV1\\n" | uint32 big-endian header length | header (canonical JSON) | ciphertext

* Content: AES-256-GCM with a random 256-bit content key and 96-bit nonce.
  The full header is used as additional authenticated data, so any change
  to the recipient list, hashes or media type breaks decryption.
* Key wrapping per recipient (ECDH-ES): an ephemeral key on the recipient's
  curve, ECDH with the recipient certificate's public key, HKDF-SHA256
  (salt = ephemeral public key, info = context + recipient CN) → 256-bit KEK,
  then AES-256-GCM wrap of the content key.

Recipients are configured (``SENTINEL_EVIDENCE_RECIPIENTS``), by default the
hub and the analyst dashboard.  The evidence store therefore only holds
ciphertext; the hub verifies hashes, the dashboard decrypts for display.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
from dataclasses import dataclass
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from encryption.identity import Identity
from encryption.pki import common_name

MAGIC = b"SSEV1\n"
CONTEXT = b"swiss-sentinel-evidence-v1"
ALGORITHM = "A256GCM"
KEY_WRAP = "ECDH-ES+HKDF-SHA256+A256GCM"
MAX_BYTES = 512 * 1024 * 1024


class EvidenceCryptoError(RuntimeError):
    pass


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"), validate=True)


def _canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _kek(shared: bytes, epk: bytes, cn: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=epk, info=CONTEXT + b"|" + cn.encode()).derive(shared)


@dataclass(frozen=True)
class Recipient:
    """A recipient that is not (necessarily) a certificate, e.g. a browser session key."""
    cn: str
    public_key: ec.EllipticCurvePublicKey

    @classmethod
    def from_certificate(cls, cert: x509.Certificate) -> "Recipient":
        key = cert.public_key()
        if not isinstance(key, ec.EllipticCurvePublicKey):
            raise EvidenceCryptoError("recipient certificates must carry EC keys")
        return cls(common_name(cert), key)

    @classmethod
    def from_raw_p256(cls, cn: str, point_b64: str) -> "Recipient":
        try:
            key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), _unb64(point_b64))
        except ValueError as exc:
            raise EvidenceCryptoError("invalid P-256 public key") from exc
        return cls(cn, key)


def public_key_raw_b64(key: ec.EllipticCurvePublicKey) -> str:
    return _b64(key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))


@dataclass(frozen=True)
class EncryptionResult:
    plaintext_sha256: str
    plaintext_size: int
    ciphertext_sha256: str
    ciphertext_size: int
    recipients: tuple[str, ...]


def encrypt_bytes(plaintext: bytes, recipients: list, media_type: str = "application/octet-stream") -> bytes:
    """Encrypt to certificates and/or :class:`Recipient` objects."""
    if not recipients:
        raise EvidenceCryptoError("at least one recipient is required")
    if len(plaintext) > MAX_BYTES:
        raise EvidenceCryptoError("evidence exceeds the 512 MB prototype limit")
    content_key = AESGCM.generate_key(bit_length=256)
    content_nonce = os.urandom(12)
    wraps = []
    for item in recipients:
        recipient = item if isinstance(item, Recipient) else Recipient.from_certificate(item)
        public_key, cn = recipient.public_key, recipient.cn
        ephemeral = ec.generate_private_key(public_key.curve)
        epk = ephemeral.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        kek = _kek(ephemeral.exchange(ec.ECDH(), public_key), epk, cn)
        wrap_nonce = os.urandom(12)
        wraps.append({
            "cn": cn,
            "curve": public_key.curve.name,
            "epk": _b64(epk),
            "nonce": _b64(wrap_nonce),
            "wrapped_key": _b64(AESGCM(kek).encrypt(wrap_nonce, content_key, cn.encode())),
        })
    header = {
        "v": 1,
        "alg": ALGORITHM,
        "key_wrap": KEY_WRAP,
        "nonce": _b64(content_nonce),
        "media_type": media_type,
        "plaintext_sha256": hashlib.sha256(plaintext).hexdigest(),
        "plaintext_size": len(plaintext),
        "recipients": wraps,
    }
    header_bytes = _canonical(header)
    ciphertext = AESGCM(content_key).encrypt(content_nonce, plaintext, header_bytes)
    return MAGIC + struct.pack(">I", len(header_bytes)) + header_bytes + ciphertext


def read_header(blob: bytes) -> tuple[dict, bytes, bytes]:
    if not blob.startswith(MAGIC):
        raise EvidenceCryptoError("not an SSEV1 evidence container")
    offset = len(MAGIC)
    if len(blob) < offset + 4:
        raise EvidenceCryptoError("truncated container")
    (length,) = struct.unpack(">I", blob[offset:offset + 4])
    offset += 4
    header_bytes = blob[offset:offset + length]
    if len(header_bytes) != length:
        raise EvidenceCryptoError("truncated container header")
    try:
        header = json.loads(header_bytes)
    except json.JSONDecodeError as exc:
        raise EvidenceCryptoError("corrupt container header") from exc
    return header, header_bytes, blob[offset + length:]


def decrypt_bytes(blob: bytes, identity: Identity) -> tuple[bytes, dict]:
    return decrypt_with_key(blob, identity.common_name, identity.private_key)


def decrypt_with_key(blob: bytes, cn: str, private_key: ec.EllipticCurvePrivateKey) -> tuple[bytes, dict]:
    header, header_bytes, ciphertext = read_header(blob)
    wrap = next((item for item in header.get("recipients", []) if item.get("cn") == cn), None)
    if wrap is None:
        raise EvidenceCryptoError(f"identity '{cn}' is not a recipient of this evidence")
    epk_bytes = _unb64(wrap["epk"])
    try:
        epk = ec.EllipticCurvePublicKey.from_encoded_point(private_key.curve, epk_bytes)
    except ValueError as exc:
        raise EvidenceCryptoError("invalid ephemeral key in container") from exc
    kek = _kek(private_key.exchange(ec.ECDH(), epk), epk_bytes, cn)
    try:
        content_key = AESGCM(kek).decrypt(_unb64(wrap["nonce"]), _unb64(wrap["wrapped_key"]), cn.encode())
        plaintext = AESGCM(content_key).decrypt(_unb64(header["nonce"]), ciphertext, header_bytes)
    except Exception as exc:
        raise EvidenceCryptoError("evidence authentication failed (tampered or wrong key)") from exc
    if hashlib.sha256(plaintext).hexdigest() != header.get("plaintext_sha256"):
        raise EvidenceCryptoError("plaintext hash mismatch after decryption")
    return plaintext, header


def encrypt_file(source: Path, destination: Path, recipients: list, media_type: str) -> EncryptionResult:
    plaintext = source.read_bytes()
    blob = encrypt_bytes(plaintext, recipients, media_type)
    destination.write_bytes(blob)
    return EncryptionResult(
        plaintext_sha256=hashlib.sha256(plaintext).hexdigest(),
        plaintext_size=len(plaintext),
        ciphertext_sha256=hashlib.sha256(blob).hexdigest(),
        ciphertext_size=len(blob),
        recipients=tuple(r.cn if isinstance(r, Recipient) else common_name(r) for r in recipients),
    )


def decrypt_file(source: Path, destination: Path, identity: Identity) -> dict:
    plaintext, header = decrypt_bytes(source.read_bytes(), identity)
    destination.write_bytes(plaintext)
    return header
