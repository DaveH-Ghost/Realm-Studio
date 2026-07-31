"""SSE helpers for session change streams."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from backend.session_events import SHUTDOWN_EVENT, subscribe, unsubscribe, wait_push
from backend.session_store import get_session_store

_KEEPALIVE_SECONDS = 15.0
_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


async def session_change_event_stream() -> AsyncIterator[str]:
    """Yield SSE payloads whenever the Studio session is mutated or alerts fire."""
    sub = subscribe()
    last_change_rev = -1
    try:
        while True:
            try:
                push = await asyncio.to_thread(wait_push, sub, _KEEPALIVE_SECONDS)
            except asyncio.CancelledError:
                break
            if push is None:
                yield ": keepalive\n\n"
                continue
            if push.event == SHUTDOWN_EVENT:
                break

            if push.event == "concurrency_limit":
                yield f"event: concurrency_limit\ndata: {json.dumps(push.data)}\n\n"
                continue

            if push.revision == last_change_rev:
                continue
            last_change_rev = push.revision
            session = get_session_store().session
            payload = {
                "revision": push.revision,
                "session_turn": session.session_turn,
                "active_agent_id": session.active_agent_id,
                "active_area_id": session.active_area_id,
            }
            yield f"event: change\ndata: {json.dumps(payload)}\n\n"
    finally:
        unsubscribe(sub)


class _QuietStreamingResponse(StreamingResponse):
    """Swallow CancelledError when uvicorn force-cancels an open SSE stream."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        except asyncio.CancelledError:
            return


def sse_streaming_response() -> StreamingResponse:
    return _QuietStreamingResponse(
        session_change_event_stream(),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )
