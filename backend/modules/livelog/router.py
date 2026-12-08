"""API strumienia na żywo: migawka bufora i Server-Sent Events."""

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse

from modules.identity import current_user
from modules.livelog.feed import MAX_ENTRIES, LiveFeed, feed

router = APIRouter(prefix="/api/live", tags=["live"])

KEEPALIVE_S = 15.0


def _frame(entry: dict[str, Any]) -> str:
    data = json.dumps(entry, ensure_ascii=False, default=str)
    return f"id: {entry['seq']}\nevent: message\ndata: {data}\n\n"


async def stream(
    source: LiveFeed,
    after: int,
    disconnected: Callable[[], Awaitable[bool]],
    keepalive: float = KEEPALIVE_S,
) -> AsyncIterator[str]:
    """Najpierw zaległe wpisy (`seq > after`), potem nowe na bieżąco; komentarz co `keepalive` s."""
    queue = source.subscribe()
    try:
        yield "retry: 2000\n\n"
        last = after
        for entry in source.snapshot(after):
            last = entry["seq"]
            yield _frame(entry)
        while not await disconnected():
            try:
                entry = await asyncio.wait_for(queue.get(), timeout=keepalive)
            except TimeoutError:
                yield ": keepalive\n\n"
                continue
            if entry["seq"] > last:  # mogło już przyjść w migawce
                last = entry["seq"]
                yield _frame(entry)
    finally:
        source.unsubscribe(queue)


@router.get("")
async def snapshot(
    after: int = 0, limit: int = MAX_ENTRIES, user=Depends(current_user)
) -> list[dict[str, Any]]:
    return feed.snapshot(after, limit)


@router.delete("")
async def clear(user=Depends(current_user)) -> dict[str, bool]:
    feed.clear()
    return {"cleared": True}


@router.get("/stream")
async def live_stream(
    request: Request,
    after: int = 0,
    last_event_id: str | None = Header(default=None),
    user=Depends(current_user),
) -> StreamingResponse:
    """SSE; po ponownym połączeniu przeglądarka podaje `Last-Event-ID` i dostaje tylko brakujące."""
    if last_event_id and last_event_id.isdigit():
        after = max(after, int(last_event_id))
    return StreamingResponse(
        stream(feed, after, request.is_disconnected),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
