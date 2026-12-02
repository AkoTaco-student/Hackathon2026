import datetime as dt
import ssl

import pytest

from encryption import signing
from encryption.identity import client_ssl_context, load_identity, server_ssl_context
from encryption.pki import PKIError, verify_issued_by_ca


def test_issued_identity_chains_to_ca(pki):
    identity = load_identity("test-client")
    verify_issued_by_ca(identity.cert, identity.ca_cert)
    assert identity.common_name == "test-client"
    assert isinstance(client_ssl_context(identity), ssl.SSLContext)
    assert isinstance(server_ssl_context(load_identity("sentinel-server")), ssl.SSLContext)


def test_envelope_roundtrip_and_tamper(pki):
    identity = load_identity("test-client")
    seen = set()
    nonce_check = lambda cn, nonce, at: (cn, nonce) not in seen and not seen.add((cn, nonce))  # noqa: E731
    envelope = signing.sign_envelope(identity, {"event_id": "evt-1", "severity": "low"}, [])
    signer = signing.verify_envelope(envelope, identity.ca_cert, nonce_check=nonce_check)
    assert signer.cn == "test-client"
    with pytest.raises(signing.SignatureError, match="replay"):
        signing.verify_envelope(envelope, identity.ca_cert, nonce_check=nonce_check)
    tampered = signing.sign_envelope(identity, {"event_id": "evt-2", "severity": "low"}, [])
    tampered["event"]["severity"] = "critical"
    with pytest.raises(signing.SignatureError, match="does not verify"):
        signing.verify_envelope(tampered, identity.ca_cert)


def test_stale_and_foreign_signer_rejected(pki):
    identity = load_identity("test-client")
    envelope = signing.sign_envelope(identity, {"event_id": "evt-3"}, [])
    later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=20)
    with pytest.raises(signing.SignatureError, match="replay window"):
        signing.verify_envelope(envelope, identity.ca_cert, replay_window_seconds=300, now=later)
    envelope["security"]["signer"] = "lacustre-legal"
    with pytest.raises(signing.SignatureError, match="CN"):
        signing.verify_envelope(envelope, identity.ca_cert)


def test_certificate_from_other_ca_rejected(pki, tmp_path):
    from tests.conftest import _make_ca
    from encryption.pki import CertificateAuthority, issue_identity
    from encryption.identity import Identity
    ca_cert, ca_key = _make_ca(tmp_path / "rogue")
    issue_identity(CertificateAuthority.load(ca_cert, ca_key), "test-client", tmp_path / "issued")
    rogue = Identity("test-client", tmp_path / "issued/test-client/cert.pem", tmp_path / "issued/test-client/key.pem", ca_cert)
    envelope = signing.sign_envelope(rogue, {"event_id": "evt-4"}, [])
    trusted_ca = load_identity("test-client").ca_cert
    with pytest.raises(signing.SignatureError, match="trusted CA"):
        signing.verify_envelope(envelope, trusted_ca)
    with pytest.raises(PKIError):
        verify_issued_by_ca(rogue.cert, trusted_ca)


def test_request_signature_binds_method_path_and_body(pki):
    identity = load_identity("tcs-desk")
    headers = signing.sign_request(identity, "POST", "/api/v1/x?a=1", b'{"k":1}')
    import hashlib
    body_sha = hashlib.sha256(b'{"k":1}').hexdigest()
    assert signing.verify_request(headers, "POST", "/api/v1/x?a=1", identity.ca_cert, actual_body_sha256=body_sha).cn == "tcs-desk"
    with pytest.raises(signing.SignatureError):
        signing.verify_request(headers, "POST", "/api/v1/y?a=1", identity.ca_cert)
    with pytest.raises(signing.SignatureError, match="body"):
        signing.verify_request(headers, "POST", "/api/v1/x?a=1", identity.ca_cert, actual_body_sha256="0" * 64)
