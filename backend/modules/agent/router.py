"""API agenta: ustawienia, stan silnika, rozmowy, załączniki i podgląd odpowiedzi na żywo (SSE)."""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import StreamingResponse

from app.core.db import get_session
from app.core.errors import DomainError, ValidationFailed
from modules.agent import config, files, runs, service
from modules.agent.engines import REGISTRY
from modules.agent.toolset import GROUPS, tools_for
from modules.audit import log_action
from modules.identity import current_user

HEARTBEAT_SECONDS = 15
STATUS_SECONDS = 60


async def same_site(request: Request) -> None:
    """Agent wykonuje polecenia, więc obca strona otwarta w przeglądarce nie może go uruchomić."""
    if request.method != "GET" and request.headers.get("sec-fetch-site") == "cross-site":
        raise DomainError("agent.cross_site", "Żądanie pochodzi z innej strony.", 403)


router = APIRouter(prefix="/api/agent", tags=["agent"], dependencies=[Depends(same_site)])
_status_cache: dict[str, tuple[float, dict[str, Any]]] = {}


@router.get("/settings")
async def get_settings_view(
    session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return config.public(await config.load(session))


@router.put("/settings")
async def put_settings(
    body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    effort = str(body.get("effort") or "")
    if effort:
        chosen = str(body.get("engine") or (await config.load(session))["engine"])
        allowed = REGISTRY[chosen].efforts if chosen in REGISTRY else ()
        if effort not in allowed:
            raise ValidationFailed([f"effort: jedno z {', '.join(allowed)} albo puste"])
    saved = await config.save(session, body)
    _status_cache.clear()
    await log_action(session, "agent.settings", {"fields": sorted(body)}, user.id)
    return config.public(saved)


@router.get("/status")
async def status(
    refresh: bool = False, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    """Czy wybrany silnik może odpowiadać. Sprawdzenie uruchamia program, więc wynik chwilę trzymamy."""
    cfg = await config.load(session)
    engine = REGISTRY.get(cfg["engine"])
    if engine is None:
        return {"engine": "", "ready": False, "version": "", "problem": ""}
    cached = _status_cache.get(cfg["engine"])
    if cached and not refresh and time.monotonic() - cached[0] < STATUS_SECONDS:
        return cached[1]
    found = {"engine": cfg["engine"], **(await engine.status(cfg)).public()}
    _status_cache[cfg["engine"]] = (time.monotonic(), found)
    return found


@router.get("/models")
async def models(session=Depends(get_session), user=Depends(current_user)) -> dict[str, Any]:
    """Modele i poziomy myślenia wybranego silnika oraz wartości domyślne z Ustawień."""
    cfg = await config.load(session)
    engine = REGISTRY.get(cfg["engine"])
    found: list[str] = []
    problem = ""
    if engine is not None:
        try:
            found = await engine.models(cfg)
        except DomainError as exc:  # nazwę modelu da się wtedy wpisać ręcznie
            problem = exc.message
    return {
        "engine": cfg["engine"],
        "models": found,
        "efforts": list(engine.efforts) if engine else [],
        "model": config.model_of(cfg) if engine else "",
        "effort": cfg["effort"],
        "problem": problem,
    }


@router.get("/tools")
async def tools(user=Depends(current_user)) -> list[dict[str, str]]:
    return [
        {"name": t.name, "group": t.group, "description": t.description}
        for t in tools_for(list(GROUPS))
    ]


@router.get("/conversations")
async def list_conversations(
    session=Depends(get_session), user=Depends(current_user)
) -> list[dict[str, Any]]:
    return await service.list_conversations(session)


@router.post("/conversations", status_code=201)
async def create_conversation(
    session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    conversation = await service.create(session, user.id)
    return await service.detail(session, conversation.id)


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return await service.detail(session, conversation_id)


@router.patch("/conversations/{conversation_id}")
async def rename_conversation(
    conversation_id: str,
    body: dict[str, Any],
    session=Depends(get_session),
    user=Depends(current_user),
) -> dict[str, Any]:
    await service.rename(session, conversation_id, body.get("title"))
    return await service.detail(session, conversation_id)


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: str, session=Depends(get_session), user=Depends(current_user)
) -> Response:
    await service.remove(session, conversation_id)
    return Response(status_code=204)


async def _raw_body(request: Request) -> bytes:
    """Ciało żądania z limitem sprawdzanym w trakcie, a nie po wczytaniu całości do pamięci."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > files.MAX_FILE_BYTES:
            limit = files.MAX_FILE_BYTES // (1024 * 1024)
            raise DomainError("agent.file_too_big", f"Plik może mieć najwyżej {limit} MB.", 413)
    return bytes(data)


@router.post("/conversations/{conversation_id}/attachments", status_code=201)
async def add_attachment(
    conversation_id: str,
    request: Request,
    name: str,
    session=Depends(get_session),
    user=Depends(current_user),
) -> dict[str, Any]:
    """Plik jako surowe ciało żądania, nazwa w zapytaniu."""
    return await service.attach(session, conversation_id, name, await _raw_body(request))


@router.delete("/conversations/{conversation_id}/attachments/{name}", status_code=204)
async def delete_attachment(
    conversation_id: str, name: str, session=Depends(get_session), user=Depends(current_user)
) -> Response:
    await service.detach(session, conversation_id, name)
    return Response(status_code=204)


@router.post("/conversations/{conversation_id}/messages", status_code=202)
async def send_message(
    conversation_id: str,
    body: dict[str, Any],
    session=Depends(get_session),
    user=Depends(current_user),
) -> dict[str, Any]:
    await service.send(session, user.id, conversation_id, body)
    return await service.detail(session, conversation_id)


@router.post("/conversations/{conversation_id}/stop")
async def stop(
    conversation_id: str, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    await service.get(session, conversation_id)
    await runs.stop(conversation_id)
    session.expire_all()
    return await service.detail(session, conversation_id)


@router.get("/conversations/{conversation_id}/stream")
async def stream(conversation_id: str, user=Depends(current_user)) -> StreamingResponse:
    """`snapshot` (stan odpowiedzi), potem `delta` i `block`, na końcu `done`."""
    return StreamingResponse(
        _events(conversation_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _sse(kind: str, data: dict[str, Any]) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


async def _events(conversation_id: str) -> AsyncIterator[str]:
    run = runs.current(conversation_id)
    if run is None:
        yield _sse("done", {"status": "", "error": ""})
        return
    queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue()
    run.listeners.add(queue)
    try:
        yield _sse("snapshot", run.snapshot())
        while True:
            try:
                kind, data = await asyncio.wait_for(queue.get(), HEARTBEAT_SECONDS)
            except TimeoutError:
                yield ": ping\n\n"
                continue
            yield _sse(kind, data)
            if kind == "done":
                return
    finally:
        run.listeners.discard(queue)
