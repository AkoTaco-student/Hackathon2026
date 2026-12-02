# Application-level cryptography

* `pki.py`: issue identities from the hackathon CA (`scripts/pki.py`) and verify chains.
* `identity.py`: load `certificates/issued/<name>/{cert,key,ca}.pem` and build TLS contexts pinned to the Sentinel CA.
* `signing.py`: ECDSA-signed HTTP requests to the Desk API (method, path, body hash, timestamp, nonce), with replay protection.
* `evidence_crypto.py`: the `SSEV1` multi-recipient container (AES-256-GCM, ECDH-ES + HKDF key wrap). The browser implementation is `app/member/js/crypto.js`.

See `docs/SECURITY_AND_PRIVACY.md`.
