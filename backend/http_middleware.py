"""Pure ASGI HTTP middleware (safe with StreamingResponse / SSE).

Starlette's ``@app.middleware("http")`` / BaseHTTPMiddleware wraps response
bodies and raises noisy CancelledError tracebacks when uvicorn force-cancels
open SSE streams on Ctrl+C. These helpers only wrap ``send`` / observe status.
"""

from __future__ import annotations

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_NO_STORE = {
    "cache-control": "no-store, no-cache, must-revalidate",
    "pragma": "no-cache",
}

_ASSET_NO_STORE = {
    "cache-control": "no-store, must-revalidate",
    "pragma": "no-cache",
}

class PublishApiMutationsMiddleware:
    """Fan out session SSE wakes after successful mutating API calls."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "")
        path = scope.get("path", "")
        track = (
            method in {"POST", "PUT", "PATCH", "DELETE"}
            and path.startswith("/api/")
            and "/stream" not in path
        )
        status_code = 0

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
            await send(message)
            if (
                track
                and message["type"] == "http.response.body"
                and not message.get("more_body", False)
                and 0 < status_code < 400
            ):
                from backend.session_events import publish_session_changed

                publish_session_changed()

        await self.app(scope, receive, send_wrapper)


class FrontendCacheHeadersMiddleware:
    """Never let browsers keep stale Studio/play shells or modules."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                if path == "/" or path.endswith(".html"):
                    for key, value in _NO_STORE.items():
                        headers[key] = value
                elif path.endswith((".js", ".mjs", ".css")) and (
                    path.startswith("/static/")
                    or path.startswith("/play/generic/assets/")
                ):
                    for key, value in _ASSET_NO_STORE.items():
                        headers[key] = value
            await send(message)

        await self.app(scope, receive, send_wrapper)
