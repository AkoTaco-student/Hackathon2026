# Certificates

* `certs/`: the material supplied with the starter. `certs/ca_dir/ec_ca_cert.pem` + `ec_ca_private.pem` (P-384) is the **trust anchor**. `certs/ca_certs.crt` comes from a *different* CA key and is not used. `python scripts/pki.py check` prints the full report.
* `issued/` (generated, gitignored): created by `python scripts/pki.py bootstrap`, which issues:
  * `sentinel-server`: the TLS certificate of the Desk listener (and of the member listener with `SENTINEL_MEMBER_TLS=true`). SAN: localhost, 127.0.0.1, the hostname, plus `SENTINEL_SERVER_SANS`.
  * `sentinel-hub`: the hub's analysis key. Members seal their check requests to its public key.
  * `tcs-desk`: the TCS expert workstation. It is the Desk API client certificate and the **only** key that opens consented member images.
  * More workstations: `python scripts/pki.py issue tcs-desk-2`. Then allow the CN in `hub/desk_api.py` or set `SENTINEL_DESK_IDENTITY`.

The CA private key in this folder is hackathon-only material. Do not publish it.
