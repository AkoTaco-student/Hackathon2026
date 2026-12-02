"""Load identities and build TLS contexts that trust only the Sentinel CA."""
from __future__ import annotations

import ssl
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from core.config import Settings, get_settings
from encryption.pki import common_name


class IdentityError(RuntimeError):
    pass


@dataclass(frozen=True)
class Identity:
    name: str
    cert_path: Path
    key_path: Path
    ca_path: Path

    @cached_property
    def cert(self) -> x509.Certificate:
        return x509.load_pem_x509_certificate(self.cert_path.read_bytes())

    @cached_property
    def cert_pem(self) -> str:
        return self.cert.public_bytes(serialization.Encoding.PEM).decode("ascii")

    @cached_property
    def private_key(self) -> ec.EllipticCurvePrivateKey:
        key = serialization.load_pem_private_key(self.key_path.read_bytes(), password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey):
            raise IdentityError(f"{self.key_path} is not an EC private key")
        return key

    @cached_property
    def ca_cert(self) -> x509.Certificate:
        return x509.load_pem_x509_certificate(self.ca_path.read_bytes())

    @property
    def common_name(self) -> str:
        return common_name(self.cert)


def load_identity(name: str, settings: Settings | None = None) -> Identity:
    settings = settings or get_settings()
    cert_path, key_path = settings.identity_files(name)
    if not cert_path.is_file() or not key_path.is_file():
        raise IdentityError(
            f"Identity '{name}' is not provisioned ({cert_path.parent}). "
            "Run: python scripts/pki.py bootstrap"
        )
    identity = Identity(name=name, cert_path=cert_path, key_path=key_path, ca_path=settings.ca_cert)
    if identity.common_name != name:
        raise IdentityError(f"Certificate CN '{identity.common_name}' does not match identity '{name}'")
    return identity


def _relax_strict(context: ssl.SSLContext) -> None:
    # Python 3.13 enables VERIFY_X509_STRICT by default, which rejects some
    # certificates from the supplied hackathon scripts (e.g. leaves without
    # authorityKeyIdentifier such as certs/client/ec_client_cert.pem) that
    # OpenSSL/Mosquitto accept. Trust is still pinned to the Sentinel CA only.
    strict = getattr(ssl, "VERIFY_X509_STRICT", 0)
    if strict:
        context.verify_flags &= ~strict


def client_ssl_context(identity: Identity) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cafile=str(identity.ca_path))
    context.load_cert_chain(certfile=str(identity.cert_path), keyfile=str(identity.key_path))
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    _relax_strict(context)
    return context


def server_ssl_context(identity: Identity, require_client_cert: bool = True) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certfile=str(identity.cert_path), keyfile=str(identity.key_path))
    context.load_verify_locations(cafile=str(identity.ca_path))
    context.verify_mode = ssl.CERT_REQUIRED if require_client_cert else ssl.CERT_OPTIONAL
    _relax_strict(context)
    return context
