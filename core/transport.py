"""Signed HTTPS client for the TCS Desk API (stdlib only), including the event stream."""
from __future__ import annotations

import http.client
import json
import ssl
import urllib.parse
from dataclasses import dataclass
from typing import Any, Callable, Iterator

from core.config import Settings, get_settings
from encryption.identity import Identity, client_ssl_context, load_identity
from encryption.signing import sign_request


class HubHTTPError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"hub returned HTTP {status}: {message}")
        self.status = status


@dataclass
class HubClient:
    identity: Identity
    base_url: str
    timeout: float = 30.0

    @classmethod
    def for_identity(cls, name: str, settings: Settings | None = None) -> "HubClient":
        settings = settings or get_settings()
        return cls(identity=load_identity(name, settings), base_url=settings.desk_url)

    def _connection(self, timeout: float | None = None) -> http.client.HTTPConnection:
        parsed = urllib.parse.urlsplit(self.base_url)
        host, port = parsed.hostname or "localhost", parsed.port
        if parsed.scheme == "https":
            context: ssl.SSLContext = client_ssl_context(self.identity)
            return http.client.HTTPSConnection(host, port or 443, timeout=timeout or self.timeout, context=context)
        return http.client.HTTPConnection(host, port or 80, timeout=timeout or self.timeout)

    def request(self, method: str, path: str, body: bytes | None = None, content_type: str = "application/json",
                params: dict[str, Any] | None = None) -> tuple[int, bytes, dict]:
        target = path + (("?" + urllib.parse.urlencode(params)) if params else "")
        headers = sign_request(self.identity, method, target, body)
        if body is not None:
            headers["Content-Type"] = content_type
            headers["Content-Length"] = str(len(body))
        connection = self._connection()
        try:
            connection.request(method, target, body=body, headers=headers)
            response = connection.getresponse()
            return response.status, response.read(), {k.lower(): v for k, v in response.getheaders()}
        finally:
            connection.close()

    def _json(self, method: str, path: str, payload: Any = None, params: dict | None = None) -> Any:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        status, data, _ = self.request(method, path, body=body, params=params)
        if status >= 400:
            raise HubHTTPError(status, data[:300].decode("utf-8", "replace"))
        return json.loads(data) if data else None

    def get_json(self, path: str, params: dict | None = None) -> Any:
        return self._json("GET", path, params=params)

    def post_json(self, path: str, payload: Any) -> Any:
        return self._json("POST", path, payload)

    def get_bytes(self, path: str) -> bytes:
        status, data, _ = self.request("GET", path)
        if status >= 400:
            raise HubHTTPError(status, data[:300].decode("utf-8", "replace"))
        return data

    def stream(self, path: str, stop: Callable[[], bool] = lambda: False) -> Iterator[dict]:
        """Yield JSON events from a Server-Sent Events endpoint until ``stop()`` or disconnect."""
        headers = sign_request(self.identity, "GET", path, None)
        headers["Accept"] = "text/event-stream"
        connection = self._connection(timeout=40)
        try:
            connection.request("GET", path, headers=headers)
            response = connection.getresponse()
            if response.status >= 400:
                raise HubHTTPError(response.status, response.read()[:300].decode("utf-8", "replace"))
            buffer = []
            while not stop():
                line = response.readline()
                if not line:
                    break
                text = line.decode("utf-8", "replace").rstrip("\r\n")
                if text.startswith("data:"):
                    buffer.append(text[5:].strip())
                elif text == "" and buffer:
                    try:
                        yield json.loads("\n".join(buffer))
                    except json.JSONDecodeError:
                        pass
                    buffer = []
        finally:
            connection.close()

