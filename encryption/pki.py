"""Minimal PKI around the hackathon CA in ``certificates/certs/ca_dir``.

The existing CA (``ec_ca_cert.pem`` + ``ec_ca_private.pem``, P-384) is the
only CA in the supplied folder that actually signed the supplied server and
client certificates, so it is the trust anchor for the whole pipeline.

Every service and workstation gets its own identity whose certificate subject
CN is its name (``sentinel-server``, ``sentinel-hub``, ``tcs-desk``). The Desk
API authorises by that CN and checks that signed requests come from it.
"""
from __future__ import annotations

import datetime as dt
import ipaddress
import os
import re
import shutil
import socket
from dataclasses import dataclass
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

IDENTITY_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")
ORG_NAME = "Swiss Sentinel Prototype"


class PKIError(RuntimeError):
    pass


@dataclass(frozen=True)
class CertificateAuthority:
    cert: x509.Certificate
    key: ec.EllipticCurvePrivateKey
    cert_path: Path

    @classmethod
    def load(cls, cert_path: Path, key_path: Path) -> "CertificateAuthority":
        if not cert_path.is_file():
            raise PKIError(f"CA certificate not found: {cert_path}")
        if not key_path.is_file():
            raise PKIError(f"CA private key not found: {key_path}")
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey):
            raise PKIError("Only EC CA keys are supported")
        if cert.public_key().public_numbers() != key.public_key().public_numbers():
            raise PKIError("CA certificate and private key do not match")
        return cls(cert=cert, key=key, cert_path=cert_path)


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def load_certificate(path: Path) -> x509.Certificate:
    return x509.load_pem_x509_certificate(path.read_bytes())


def common_name(cert: x509.Certificate) -> str:
    attrs = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    if not attrs:
        raise PKIError("Certificate has no subject CN")
    return str(attrs[0].value)


def verify_issued_by_ca(cert: x509.Certificate, ca_cert: x509.Certificate, at: dt.datetime | None = None) -> None:
    """Raise ``PKIError`` unless ``cert`` is a currently valid leaf of ``ca_cert``."""
    moment = at or _now()
    try:
        cert.verify_directly_issued_by(ca_cert)
    except Exception as exc:  # cryptography raises ValueError/TypeError/InvalidSignature
        raise PKIError(f"certificate not issued by the trusted CA ({type(exc).__name__})") from exc
    if not (cert.not_valid_before_utc <= moment <= cert.not_valid_after_utc):
        raise PKIError("certificate is outside its validity period")
    if not (ca_cert.not_valid_before_utc <= moment <= ca_cert.not_valid_after_utc):
        raise PKIError("CA certificate is outside its validity period")


def _sans(names: list[str]) -> list[x509.GeneralName]:
    result: list[x509.GeneralName] = []
    for name in names:
        try:
            result.append(x509.IPAddress(ipaddress.ip_address(name)))
        except ValueError:
            result.append(x509.DNSName(name))
    return result


def default_server_names() -> list[str]:
    names = ["localhost", "127.0.0.1", "::1"]
    host = socket.gethostname()
    if host:
        names.append(host)
        if not host.endswith(".local"):
            names.append(f"{host}.local")
    extra = os.getenv("SENTINEL_SERVER_SANS", "")
    names.extend(item.strip() for item in extra.split(",") if item.strip())
    seen: list[str] = []
    for name in names:
        if name not in seen:
            seen.append(name)
    return seen


def issue_identity(
    ca: CertificateAuthority,
    name: str,
    out_dir: Path,
    *,
    server: bool = False,
    san_names: list[str] | None = None,
    days: int = 397,
    role: str = "participant",
    overwrite: bool = False,
) -> Path:
    """Create ``out_dir/<name>/{key.pem,cert.pem,ca.pem}`` signed by ``ca``.

    Client identities carry ``clientAuth``; the server identity carries both
    ``serverAuth`` and ``clientAuth`` and the given subject alternative names.
    ``keyAgreement`` is set because evidence is ECDH-wrapped to the hub and
    dashboard certificates.
    """
    if not IDENTITY_RE.match(name):
        raise PKIError(f"Identity '{name}' must match {IDENTITY_RE.pattern}")
    target = out_dir / name
    if target.exists() and any(target.iterdir()) and not overwrite:
        return target
    target.mkdir(parents=True, exist_ok=True)

    key = ec.generate_private_key(ec.SECP256R1())
    now = _now()
    not_after = min(now + dt.timedelta(days=days), ca.cert.not_valid_after_utc)
    subject = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "CH"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, ORG_NAME),
        x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, role),
        x509.NameAttribute(NameOID.COMMON_NAME, name),
    ])
    eku = [ExtendedKeyUsageOID.CLIENT_AUTH]
    if server:
        eku.insert(0, ExtendedKeyUsageOID.SERVER_AUTH)
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(ca.cert.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(not_after)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(
            digital_signature=True, content_commitment=False, key_encipherment=False,
            data_encipherment=False, key_agreement=True, key_cert_sign=False, crl_sign=False,
            encipher_only=False, decipher_only=False), critical=True)
        .add_extension(x509.ExtendedKeyUsage(eku), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca.key.public_key()), critical=False)
    )
    names = san_names if san_names is not None else ([] if not server else default_server_names())
    if server or names:
        builder = builder.add_extension(x509.SubjectAlternativeName(_sans(names or [name])), critical=False)
    cert = builder.sign(ca.key, hashes.SHA256())

    key_path = target / "key.pem"
    key_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    try:
        os.chmod(key_path, 0o600)
    except OSError:
        pass
    (target / "cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    shutil.copyfile(ca.cert_path, target / "ca.pem")
    return target


def describe(path: Path) -> dict:
    cert = load_certificate(path)
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        names = [str(item.value) for item in san]
    except x509.ExtensionNotFound:
        names = []
    return {
        "cn": common_name(cert),
        "issuer": cert.issuer.rfc4514_string(),
        "not_before": cert.not_valid_before_utc.isoformat(),
        "not_after": cert.not_valid_after_utc.isoformat(),
        "san": names,
        "curve": getattr(cert.public_key(), "curve", None).name if hasattr(cert.public_key(), "curve") else None,
    }
