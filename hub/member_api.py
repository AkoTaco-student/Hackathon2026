"""Public member interface (TCS Digital Assistance web app + its API).

No accounts: a session is a random token plus a P-256 public key generated in
the browser. Everything the member sends is sealed to the hub key; everything
the hub sends back over the event stream is sealed to the session key.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import defaultdict, deque

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from core.config import ROOT
from hub.service import RejectedSubmission, SentinelService

LOG = logging.getLogger("sentinel.member_api")
STATIC = ROOT / "app" / "member"
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
                               "img-src 'self' blob: data:; connect-src 'self'; worker-src 'self' blob:; frame-ancestors 'none'; "
                               "base-uri 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(self), microphone=(self), geolocation=()",
    "Cache-Control": "no-store",
}


class _RateLimit:
    def __init__(self, per_hour: int) -> None:
        self.per_hour = per_hour
        self.hits: dict[str, deque] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= self.per_hour:
            return False
        q.append(now)
        return True


def build_member_app(service: SentinelService) -> Starlette:
    limiter = _RateLimit(per_hour=40)

    def error(status: int, message: str, who: str | None = None, record: bool = True) -> JSONResponse:
        if record:
            service.store.add_rejection("member", who, message)
            service.bus.publish("desk", {"type": "rejection"})
        return JSONResponse({"error": message}, status_code=status, headers=SECURITY_HEADERS)

    def session_of(request: Request) -> dict:
        return service.session_for(request.headers.get("x-session-token") or request.query_params.get("token"))

    async def index(request: Request) -> Response:
        return FileResponse(STATIC / "index.html", headers=SECURITY_HEADERS)

    async def config(request: Request) -> Response:
        d = service.config
        return JSONResponse({
            "product": "TCS Digital Assistance", "meter_label": {"en": "Risk level", "fr": "Niveau de risque"},
            "keys": service.public_keys(), "languages": ["en", "fr"], "default_language": "en",
            "retention_days": service.settings.evidence_retention_days,
            "bands": {band: {"title": t["title"], "explain": t["explain"]} for band, t in d["band_text"].items()},
            "ai_configured": bool(service.llm), "max_upload_bytes": service.settings.max_upload_bytes,
            "tcs_contact": service.channels.official_channel("tcs"),
            "emergency": {"already_paid": service.channels.emergency("already_paid", "en"),
                          "gave_codes": service.channels.emergency("gave_codes", "en")},
            "emergency_fr": {"already_paid": service.channels.emergency("already_paid", "fr"),
                             "gave_codes": service.channels.emergency("gave_codes", "fr")},
        }, headers=SECURITY_HEADERS)

    async def create_session(request: Request) -> Response:
        try:
            body = await request.json()
            result = service.create_session(str(body.get("public_key", "")), str(body.get("lang", "en")),
                                            simulated=bool(body.get("simulated", False)))
        except Exception as exc:  # noqa: BLE001
            return error(400, f"invalid session request: {type(exc).__name__}")
        return JSONResponse(result, headers=SECURITY_HEADERS)

    async def submit(request: Request) -> Response:
        if int(request.headers.get("content-length", "0")) > service.settings.max_upload_bytes * 2:
            return error(413, "submission too large")
        try:
            session = session_of(request)
        except PermissionError as exc:
            return error(401, str(exc))
        if not limiter.allow(session["session_id"]):
            return error(429, "too many reports from this session, please wait", session["session_id"])
        try:
            body = await request.json()
            report_id = await asyncio.to_thread(
                service.submit, session, str(body["analysis"]), body.get("evidence"), bool(body.get("consent")),
                body.get("scenario_ref"))
        except RejectedSubmission as exc:
            return error(422, str(exc), session["session_id"])
        except (KeyError, ValueError, json.JSONDecodeError) as exc:
            return error(400, f"malformed submission: {type(exc).__name__}", session["session_id"])
        return JSONResponse({"report_id": report_id, "status": "analysing"}, headers=SECURITY_HEADERS)

    async def add_to_case(request: Request) -> Response:
        if int(request.headers.get("content-length", "0")) > service.settings.max_upload_bytes * 2:
            return error(413, "submission too large")
        try:
            session = session_of(request)
        except PermissionError as exc:
            return error(401, str(exc))
        if not limiter.allow(session["session_id"]):
            return error(429, "too many reports from this session, please wait", session["session_id"])
        try:
            body = await request.json()
            report_id = await asyncio.to_thread(service.add_to_case, session, request.path_params["report_id"],
                                                str(body["analysis"]), body.get("evidence"), bool(body.get("consent")))
        except PermissionError as exc:
            return error(403, str(exc), session["session_id"])
        except RejectedSubmission as exc:
            return error(422, str(exc), session["session_id"])
        except (KeyError, ValueError, json.JSONDecodeError) as exc:
            return error(400, f"malformed submission: {type(exc).__name__}", session["session_id"])
        return JSONResponse({"report_id": report_id, "status": "analysing"}, headers=SECURITY_HEADERS)

    async def my_cases(request: Request) -> Response:
        try:
            session = session_of(request)
        except PermissionError as exc:
            return error(401, str(exc), record=False)
        return JSONResponse(await asyncio.to_thread(service.my_cases, session["session_id"]), headers=SECURITY_HEADERS)

    async def message(request: Request) -> Response:
        return await _followup(request, "message")

    async def feedback(request: Request) -> Response:
        return await _followup(request, "feedback")

    async def _followup(request: Request, kind: str) -> Response:
        try:
            session = session_of(request)
            body = await request.json()
            fn = service.member_message if kind == "message" else service.member_feedback
            await asyncio.to_thread(fn, session, request.path_params["report_id"], str(body["sealed"]))
        except PermissionError as exc:
            return error(403, str(exc))
        except RejectedSubmission as exc:
            return error(422, str(exc))
        except (KeyError, ValueError, json.JSONDecodeError) as exc:
            return error(400, f"malformed request: {type(exc).__name__}")
        return JSONResponse({"ok": True}, headers=SECURITY_HEADERS)

    async def stream(request: Request) -> Response:
        try:
            session = session_of(request)
        except PermissionError as exc:
            return error(401, str(exc), record=False)
        channel = f"session:{session['session_id']}"
        queue = service.bus.subscribe(channel)
        hello = service.seal_for(session, {"type": "history", "items": await asyncio.to_thread(service.history, session["session_id"])})

        async def events():
            try:
                yield "retry: 3000\n\n"
                yield f"data: {json.dumps(hello)}\n\n"
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        data = await asyncio.wait_for(queue.get(), timeout=15)
                        yield f"data: {data}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
            finally:
                service.bus.unsubscribe(channel, queue)

        headers = {**SECURITY_HEADERS, "X-Accel-Buffering": "no"}
        return StreamingResponse(events(), media_type="text/event-stream", headers=headers)

    async def health(request: Request) -> Response:
        return JSONResponse({"ok": True, "service": "tcs-digital-assistance"})

    static = _revalidate(StaticFiles(directory=str(STATIC)))
    routes = [
        Route("/", index, methods=["GET"]),
        Route("/health", health, methods=["GET"]),
        Route("/api/member/config", config, methods=["GET"]),
        Route("/api/member/session", create_session, methods=["POST"]),
        Route("/api/member/reports", submit, methods=["POST"]),
        Route("/api/member/reports/{report_id}/messages", message, methods=["POST"]),
        Route("/api/member/reports/{report_id}/add", add_to_case, methods=["POST"]),
        Route("/api/member/cases", my_cases, methods=["GET"]),
        Route("/api/member/reports/{report_id}/feedback", feedback, methods=["POST"]),
        Route("/api/member/stream", stream, methods=["GET"]),
        Mount("/static", app=static, name="static"),
    ]
    return Starlette(routes=routes)


def _revalidate(app):
    """Static files: the browser must check for a newer version on every load (ETag makes that cheap),
    so an update of the member app never runs with a stale stylesheet or script."""
    async def wrapped(scope, receive, send):
        async def send_with_header(message):
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"cache-control"]
                headers.append((b"cache-control", b"no-cache"))
                message = {**message, "headers": headers}
            await send(message)
        await app(scope, receive, send_with_header)
    return wrapped
