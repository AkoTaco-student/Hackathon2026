"""Application-level cryptography for Swiss Sentinel.

* ``pki``             – issue/verify X.509 identities from the hackathon CA.
* ``identity``        – load an identity (cert + key) and build TLS contexts.
* ``signing``         – ECDSA-signed envelopes and HTTP requests,
                        with replay protection (timestamp window + nonce).
* ``evidence_crypto`` – multi-recipient AES-256-GCM evidence encryption
                        (ECDH-ES + HKDF key wrapping per recipient).

Transport security (TLS/mTLS) is configured separately; these layers make
sure that (a) the hub can prove which organisation produced an event even
if a broker or proxy is compromised, and (b) the broker and evidence store
only ever hold evidence ciphertext.
"""
