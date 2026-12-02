import pytest

from encryption.evidence_crypto import EvidenceCryptoError, decrypt_bytes, encrypt_bytes, read_header
from encryption.identity import load_identity


def test_multi_recipient_encryption(pki):
    hub, dash, org = (load_identity(n) for n in ("sentinel-hub", "tcs-desk", "test-client"))
    blob = encrypt_bytes(b"evidence bytes" * 100, [hub.cert, dash.cert], "image/jxl")
    header, _, _ = read_header(blob)
    assert {r["cn"] for r in header["recipients"]} == {"sentinel-hub", "tcs-desk"}
    assert b"evidence bytes" not in blob
    for identity in (hub, dash):
        plaintext, hdr = decrypt_bytes(blob, identity)
        assert plaintext == b"evidence bytes" * 100 and hdr["media_type"] == "image/jxl"
    with pytest.raises(EvidenceCryptoError, match="not a recipient"):
        decrypt_bytes(blob, org)


def test_tampering_is_detected(pki):
    hub = load_identity("sentinel-hub")
    blob = bytearray(encrypt_bytes(b"x" * 64, [hub.cert]))
    blob[-5] ^= 0xFF
    with pytest.raises(EvidenceCryptoError):
        decrypt_bytes(bytes(blob), hub)
    blob = encrypt_bytes(b"x" * 64, [hub.cert]).replace(b'"application/octet-stream"', b'"application/octet-strean"')
    with pytest.raises(EvidenceCryptoError):
        decrypt_bytes(blob, hub)
