"""Shared fixtures. Tests use a throw-away CA so they never touch real keys."""
from __future__ import annotations

import datetime as dt
import os
import shutil
import socket
import ssl
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


ROOT = Path(__file__).resolve().parents[1]
def _make_ca(directory: Path) -> tuple[Path, Path]:
    """Self-signed P-384 test CA mirroring the hackathon CA (CA:TRUE, keyCertSign)."""
    key = ec.generate_private_key(ec.SECP384R1())
    name = x509.Name([x509.NameAttribute(NameOID.COUNTRY_NAME, "CH"), x509.NameAttribute(NameOID.COMMON_NAME, "TestCA")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(days=1))
            .not_valid_after(now + dt.timedelta(days=30))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False,
                                         data_encipherment=False, key_agreement=False, key_cert_sign=True, crl_sign=True,
                                         encipher_only=False, decipher_only=False), critical=True)
            .sign(key, hashes.SHA256()))
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "ca.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (directory / "ca.key").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                         serialization.NoEncryption()))
    return directory / "ca.pem", directory / "ca.key"


@pytest.fixture(scope="session")
def pki(tmp_path_factory):
    """Point Settings at a temporary CA/identities/database and issue all identities."""
    from core.config import reset_settings_cache
    from encryption.pki import CertificateAuthority, issue_identity

    base = tmp_path_factory.mktemp("sentinel")
    ca_cert, ca_key = _make_ca(base / "ca")
    issued = base / "issued"
    env = {
        "SENTINEL_CA_CERT": str(ca_cert), "SENTINEL_CA_KEY": str(ca_key), "SENTINEL_ISSUED_DIR": str(issued),
        "SENTINEL_DB": str(base / "hub.db"), "SENTINEL_EVIDENCE_DIR": str(base / "evidence"),
        "SENTINEL_CACHE_DIR": str(base / "cache"),
        "SENTINEL_DESK_PORT": str(_free_port()), "SENTINEL_DESK_HOST": "127.0.0.1",
        "SENTINEL_MEMBER_PORT": str(_free_port()), "SENTINEL_MEMBER_HOST": "127.0.0.1", "SENTINEL_MEMBER_URL": "",
        "SENTINEL_MEMBER_TLS": "false", "AI_ENABLED": "false", "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost",
    }
    previous = {key: os.environ.get(key) for key in env}
    os.environ.update(env)
    reset_settings_cache()
    ca = CertificateAuthority.load(ca_cert, ca_key)
    issue_identity(ca, "sentinel-server", issued, server=True, san_names=["localhost", "127.0.0.1"], role="service")
    for name in ["sentinel-hub", "tcs-desk", "test-client"]:
        issue_identity(ca, name, issued)
    yield base
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    reset_settings_cache()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def service(pki, tmp_path):
    """In-process SentinelService on a fresh database (no network)."""
    from core.config import get_settings, reset_settings_cache
    from hub.service import SentinelService

    os.environ["SENTINEL_DB"] = str(tmp_path / "hub.db")
    os.environ["SENTINEL_EVIDENCE_DIR"] = str(tmp_path / "evidence")
    reset_settings_cache()
    svc = SentinelService(get_settings())
    svc._sync_followups = True
    yield svc
    svc.pool.shutdown(wait=True)


@pytest.fixture
def hub_servers(pki, tmp_path):
    """Both real listeners (member HTTP + Desk mTLS) in a background event loop, fresh state per test."""
    import asyncio

    import uvicorn

    from core.config import get_settings, reset_settings_cache
    from encryption.identity import load_identity
    from hub.desk_api import build_desk_app
    from hub.member_api import build_member_app
    from hub.service import SentinelService

    os.environ["SENTINEL_DB"] = str(tmp_path / "hub.db")
    os.environ["SENTINEL_EVIDENCE_DIR"] = str(tmp_path / "evidence")
    os.environ["SENTINEL_CACHE_DIR"] = str(tmp_path / "cache")
    os.environ["SENTINEL_DESK_PORT"] = str(_free_port())
    os.environ["SENTINEL_MEMBER_PORT"] = str(_free_port())
    reset_settings_cache()
    settings = get_settings()
    svc = SentinelService(settings)
    identity = load_identity(settings.server_identity)
    desk = uvicorn.Server(uvicorn.Config(
        build_desk_app(svc), host="127.0.0.1", port=settings.desk_port, log_level="warning",
        ssl_certfile=str(identity.cert_path), ssl_keyfile=str(identity.key_path),
        ssl_ca_certs=str(identity.ca_path), ssl_cert_reqs=ssl.CERT_REQUIRED))
    member = uvicorn.Server(uvicorn.Config(build_member_app(svc), host="127.0.0.1", port=settings.member_port, log_level="warning"))
    loop = asyncio.new_event_loop()

    def run() -> None:
        asyncio.set_event_loop(loop)
        svc.bus.bind(loop)
        loop.run_until_complete(asyncio.gather(desk.serve(), member.serve()))

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not (desk.started and member.started) and time.time() < deadline:
        time.sleep(0.05)
    yield {"settings": settings, "service": svc}
    desk.should_exit = member.should_exit = True
    thread.join(timeout=5)
    svc.pool.shutdown(wait=False)
    shutil.rmtree(tmp_path / "evidence", ignore_errors=True)
