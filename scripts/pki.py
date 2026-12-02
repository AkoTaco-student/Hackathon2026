#!/usr/bin/env python3
"""Provision certificates for every pipeline identity from the hackathon CA.

Examples::

    python scripts/pki.py check                       # diagnose the supplied certificate folder
    python scripts/pki.py bootstrap                    # sentinel-server, sentinel-hub, tcs-desk
    python scripts/pki.py issue tcs-desk-2             # a second analyst workstation
    python scripts/pki.py list
"""
from __future__ import annotations

import sys
from pathlib import Path as _BootstrapPath
sys.path.insert(0, str(_BootstrapPath(__file__).resolve().parents[1]))

import argparse

from core.config import ROOT, get_settings
from encryption.pki import CertificateAuthority, PKIError, describe, issue_identity, load_certificate, verify_issued_by_ca

LEGACY = ROOT / "certificates" / "certs"


def cmd_check(_: argparse.Namespace) -> int:
    settings = get_settings()
    ca = CertificateAuthority.load(settings.ca_cert, settings.ca_key)
    print(f"Trust anchor: {settings.ca_cert.relative_to(ROOT)}  ({ca.cert.subject.rfc4514_string()}, "
          f"valid until {ca.cert.not_valid_after_utc:%Y-%m-%d})")
    status = 0
    for path in sorted(LEGACY.rglob("*.pem")) + sorted(LEGACY.rglob("*.crt")):
        try:
            cert = load_certificate(path)
        except ValueError:
            continue  # private keys / CSRs
        rel = path.relative_to(ROOT)
        if cert.subject == cert.issuer:
            same = cert.public_key().public_numbers() == ca.cert.public_key().public_numbers()
            print(f"  {'OK  ' if same else 'WARN'} {rel}: self-signed CA {'(trust anchor)' if same else '(DIFFERENT CA key - not used)'}")
            continue
        try:
            verify_issued_by_ca(cert, ca.cert)
            print(f"  OK   {rel}: {describe(path)['cn']} issued by trust anchor, expires {cert.not_valid_after_utc:%Y-%m-%d}")
        except PKIError as exc:
            status = 1
            print(f"  WARN {rel}: {exc} - not used by the pipeline")
    return status


def _issue_all(names: list[str], server: bool = False, overwrite: bool = False, role: str = "participant") -> None:
    settings = get_settings()
    ca = CertificateAuthority.load(settings.ca_cert, settings.ca_key)
    for name in names:
        existed = (settings.issued_dir / name / "cert.pem").is_file()
        target = issue_identity(ca, name, settings.issued_dir, server=server, overwrite=overwrite, role=role)
        info = describe(target / "cert.pem")
        state = "kept   " if existed and not overwrite else "issued "
        extra = f" SAN={','.join(info['san'])}" if info["san"] else ""
        print(f"  {state} {name:<24} expires {info['not_after'][:10]}{extra}")


def cmd_bootstrap(args: argparse.Namespace) -> int:
    settings = get_settings()
    print("Server identity (TCS Desk HTTPS listener; optional member HTTPS):")
    _issue_all([settings.server_identity], server=True, overwrite=args.force, role="service")
    print("Hub analysis key (decrypts member analysis envelopes in memory):")
    _issue_all([settings.hub_identity], overwrite=args.force, role="service")
    print("TCS Desk workstation (Desk API client + the only key that opens consented evidence):")
    _issue_all([settings.desk_identity], overwrite=args.force, role="analyst")
    return 0


def cmd_issue(args: argparse.Namespace) -> int:
    _issue_all(args.names, server=args.server, overwrite=args.force,
               role="service" if args.server else "participant")
    return 0


def cmd_list(_: argparse.Namespace) -> int:
    settings = get_settings()
    if not settings.issued_dir.exists():
        print("No identities issued yet. Run: python scripts/pki.py bootstrap --scenario <file>")
        return 1
    for cert in sorted(settings.issued_dir.glob("*/cert.pem")):
        info = describe(cert)
        print(f"{info['cn']:<26} expires {info['not_after'][:10]}  {','.join(info['san'])}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="verify the supplied certificates against the CA").set_defaults(func=cmd_check)
    boot = sub.add_parser("bootstrap", help="issue the server, hub and TCS Desk identities")
    boot.add_argument("--force", action="store_true", help="re-issue identities that already exist")
    boot.set_defaults(func=cmd_bootstrap)
    issue = sub.add_parser("issue", help="issue one or more named identities")
    issue.add_argument("names", nargs="+")
    issue.add_argument("--server", action="store_true")
    issue.add_argument("--force", action="store_true")
    issue.set_defaults(func=cmd_issue)
    sub.add_parser("list", help="list issued identities").set_defaults(func=cmd_list)
    args = parser.parse_args()
    try:
        return args.func(args)
    except PKIError as exc:
        print(f"PKI error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
