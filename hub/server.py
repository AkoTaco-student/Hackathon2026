"""Swiss Sentinel hub: one process, two HTTP listeners.

* Member listener (default http://localhost:8080): TCS Digital Assistance web app + API.
  Payloads are encrypted at the application layer to the hub / Desk keys, so plain HTTP on
  localhost is acceptable for the demo; set SENTINEL_MEMBER_TLS=true to serve HTTPS.
* Desk listener (default https://localhost:8443): mutual TLS + signed requests.

    python -m hub.server [--reset]
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import shutil
import ssl

import uvicorn

from core.config import get_settings
from encryption.identity import load_identity
from hub.desk_api import build_desk_app
from hub.member_api import build_member_app
from hub.service import SentinelService

LOG = logging.getLogger("sentinel.hub")


async def _housekeeping(service: SentinelService) -> None:
    while True:
        removed = await asyncio.to_thread(service.purge_expired_evidence)
        if removed:
            LOG.info("Deleted %d expired evidence file(s)", removed)
        await asyncio.sleep(3600)


async def serve(reset: bool = False) -> None:
    settings = get_settings()
    if reset:
        for suffix in ("", "-wal", "-shm"):
            settings.db_path.with_name(settings.db_path.name + suffix).unlink(missing_ok=True)
        shutil.rmtree(settings.evidence_dir, ignore_errors=True)
        LOG.warning("Hub state reset (database + evidence removed)")
    service = SentinelService(settings)
    service.bus.bind(asyncio.get_running_loop())

    server_identity = load_identity(settings.server_identity, settings)
    desk = uvicorn.Server(uvicorn.Config(
        build_desk_app(service), host=settings.desk_bind_host, port=settings.desk_port, log_level="warning",
        ssl_certfile=str(server_identity.cert_path), ssl_keyfile=str(server_identity.key_path),
        ssl_ca_certs=str(server_identity.ca_path), ssl_cert_reqs=ssl.CERT_REQUIRED))
    member_tls = settings.member_public_url.startswith("https://")
    member_kwargs = dict(ssl_certfile=str(server_identity.cert_path), ssl_keyfile=str(server_identity.key_path)) if member_tls else {}
    member = uvicorn.Server(uvicorn.Config(build_member_app(service), host=settings.member_bind_host,
                                           port=settings.member_port, log_level="warning", **member_kwargs))
    LOG.info("Member app   %s", settings.member_public_url)
    LOG.info("TCS Desk API %s (client certificate %s required)", settings.desk_url, settings.desk_identity)
    model = service.model_status()
    LOG.info("AI: %s | OCR: %s", (f"Apertus model server {settings.ai_base_url}: "
                                  + ("ready (" + ", ".join(model.get("models", [])) + ")" if model.get("online") else
                                     "not running yet - rules + community decide until it is (scripts/sentinel.sh model-start)"))
             if settings.ai_configured else "disabled (AI_ENABLED=false)", "on" if settings.ocr_enabled else "off")
    housekeeping = asyncio.create_task(_housekeeping(service))
    try:
        await asyncio.gather(desk.serve(), member.serve())
    finally:
        housekeeping.cancel()
        service.pool.shutdown(wait=False, cancel_futures=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="wipe the hub database and stored evidence first")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    asyncio.run(serve(args.reset))


if __name__ == "__main__":
    main()
