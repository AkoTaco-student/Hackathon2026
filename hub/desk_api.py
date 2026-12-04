"""TCS Intelligence Desk API (HTTPS, client certificate + ECDSA-signed requests).

Only the ``tcs-desk`` identity may read reports or act. Evidence is served as
ciphertext: it was encrypted in the member's browser to the Desk key, so the
hub cannot open it - the Desk workstation decrypts locally.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from typing import Callable

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from encryption.signing import SignatureError, verify_request
from hub.service import SentinelService
from hub.views import campaign_view, desk_snapshot, report_detail

LOG = logging.getLogger("sentinel.desk_api")


class HTTPError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status, self.detail = status, detail


def build_desk_app(service: SentinelService) -> Starlette:
    settings = service.settings
    ca_cert = service.hub_identity.ca_cert
    allowed = {settings.desk_identity}

    async def authenticate(request: Request, body: bytes | None = None) -> str:
        query = request.scope.get("query_string", b"").decode("latin-1")
        target = request.url.path + (f"?{query}" if query else "")
        try:
            signer = verify_request(request.headers, request.method, target, ca_cert, settings.replay_window_seconds,
                                    nonce_check=lambda cn, nonce, at: service.store.use_nonce(f"desk:{cn}", nonce, settings.replay_window_seconds),
                                    actual_body_sha256=hashlib.sha256(body or b"").hexdigest())
        except SignatureError as exc:
            service.store.add_rejection("desk", None, f"request signature: {exc}")
            service.bus.publish("desk", {"type": "rejection"})
            raise HTTPError(401, f"authentication failed: {exc}") from exc
        if signer.cn not in allowed:
            service.store.add_rejection("desk", signer.cn, "identity not allowed on the Desk API")
            raise HTTPError(403, "this identity may not use the Desk API")
        return signer.cn

    def endpoint(handler: Callable) -> Callable:
        async def wrapped(request: Request) -> Response:
            try:
                return await handler(request)
            except HTTPError as exc:
                return JSONResponse({"error": exc.detail}, status_code=exc.status)
            except KeyError as exc:
                return JSONResponse({"error": f"not found: {exc}"}, status_code=404)
            except ValueError as exc:
                return JSONResponse({"error": str(exc)}, status_code=400)
            except Exception:  # noqa: BLE001
                LOG.exception("Desk API handler failed")
                return JSONResponse({"error": "internal error"}, status_code=500)
        return wrapped

    async def body_json(request: Request) -> tuple[dict, str]:
        body = await request.body()
        actor = await authenticate(request, body)
        try:
            return (json.loads(body or b"{}"), actor)
        except json.JSONDecodeError as exc:
            raise HTTPError(400, "invalid JSON") from exc

    async def health(request: Request) -> Response:
        return JSONResponse({"ok": True, "service": "tcs-intelligence-desk", "auth": "mTLS + ECDSA-signed requests"})

    async def snapshot(request: Request) -> Response:
        await authenticate(request)
        return JSONResponse(await asyncio.to_thread(desk_snapshot, service))

    async def get_report(request: Request) -> Response:
        await authenticate(request)
        report = service.store.report(request.path_params["report_id"])
        if not report:
            raise HTTPError(404, "report not found")
        return JSONResponse(report_detail(report, service))

    async def get_evidence(request: Request) -> Response:
        await authenticate(request)
        row = service.store.evidence(request.path_params["report_id"])
        if not row:
            raise HTTPError(404, "no consented evidence for this report (or it expired)")
        from pathlib import Path
        data = Path(row["path"]).read_bytes()
        return Response(data, media_type="application/x-sentinel-evidence", headers={"X-Sentinel-SHA256": row["sha256"]})

    async def review(request: Request) -> Response:
        payload, actor = await body_json(request)
        risk = payload.get("risk_percent")
        result = await asyncio.to_thread(
            service.desk_review, actor, request.path_params["report_id"], str(payload.get("verdict", "")),
            int(risk) if risk not in (None, "") else None, payload.get("scam_type") or None, payload.get("brand") or None,
            (payload.get("note") or None), (payload.get("reply") or None))
        return JSONResponse(result)

    async def reply(request: Request) -> Response:
        payload, actor = await body_json(request)
        text = str(payload.get("text", "")).strip()
        if not text:
            raise HTTPError(400, "empty reply")
        return JSONResponse(await asyncio.to_thread(service.desk_reply, actor, request.path_params["report_id"], text))

    async def analyst(request: Request) -> Response:
        payload, _actor = await body_json(request)
        try:
            result = await asyncio.to_thread(service.case_analyst, request.path_params["report_id"], bool(payload.get("use_ai", True)))
        except KeyError:
            raise HTTPError(404, "report not found")
        return JSONResponse(result)

    async def get_campaign(request: Request) -> Response:
        await authenticate(request)
        campaign = service.store.campaign(request.path_params["campaign_id"])
        if not campaign:
            raise HTTPError(404, "campaign not found")
        return JSONResponse(campaign_view(campaign, service))

    async def campaign_decision(request: Request) -> Response:
        payload, actor = await body_json(request)
        return JSONResponse(await asyncio.to_thread(service.desk_campaign_decision, actor, request.path_params["campaign_id"],
                                                    str(payload.get("decision", "")), payload.get("note") or None))

    async def investigate(request: Request) -> Response:
        await body_json(request)
        started = service.schedule_investigation(request.path_params["campaign_id"], force=True)
        return JSONResponse({"started": started, "reason": None if started else "AI not configured"})

    async def stream(request: Request) -> Response:
        await authenticate(request)
        queue = service.bus.subscribe("desk")

        async def events():
            try:
                yield "retry: 3000\n\n"
                yield 'data: {"type":"hello"}\n\n'
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        data = await asyncio.wait_for(queue.get(), timeout=15)
                        yield f"data: {data}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
            finally:
                service.bus.unsubscribe("desk", queue)

        return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    routes = [
        Route("/health", endpoint(health), methods=["GET"]),
        Route("/api/v1/desk/snapshot", endpoint(snapshot), methods=["GET"]),
        Route("/api/v1/desk/stream", endpoint(stream), methods=["GET"]),
        Route("/api/v1/desk/reports/{report_id}", endpoint(get_report), methods=["GET"]),
        Route("/api/v1/desk/reports/{report_id}/evidence", endpoint(get_evidence), methods=["GET"]),
        Route("/api/v1/desk/reports/{report_id}/review", endpoint(review), methods=["POST"]),
        Route("/api/v1/desk/reports/{report_id}/reply", endpoint(reply), methods=["POST"]),
        Route("/api/v1/desk/reports/{report_id}/analyst", endpoint(analyst), methods=["POST"]),
        Route("/api/v1/desk/campaigns/{campaign_id}", endpoint(get_campaign), methods=["GET"]),
        Route("/api/v1/desk/campaigns/{campaign_id}/decision", endpoint(campaign_decision), methods=["POST"]),
        Route("/api/v1/desk/campaigns/{campaign_id}/investigate", endpoint(investigate), methods=["POST"]),
    ]
    return Starlette(routes=routes)
