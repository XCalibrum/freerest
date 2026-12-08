"""API tematów: definicja i konfiguracja, publikacja z kluczem/nagłówkami, log,
konsumpcja przez HTTP (grupy, offsety, lag, reset), nack, replay z DLT i purge."""

from typing import Any

from fastapi import APIRouter, Depends, Request

from app.core.db import get_session
from modules.events import log as evlog
from modules.events import service as svc
from modules.events.consume import consume as consume_topic
from modules.events.consume import groups as list_groups
from modules.events.consume import nack as nack_record
from modules.events.consume import replay as replay_records
from modules.events.consume import reset_group as reset_offsets
from modules.identity import current_user


def _source(request: Request, body: dict[str, Any]) -> str:
    """Kto opublikował: wskazany źródło albo adres klienta."""
    return str(body.get("source", "")) or (request.client.host if request.client else "ui")


def _client(request: Request, client: str) -> str:
    return client or (request.client.host if request.client else "")


router = APIRouter(prefix="/api/topics", tags=["events"])


@router.get("")
async def list_topics(system: str = "", session=Depends(get_session), user=Depends(current_user)):
    return [t.public() for t in await svc.list_topics(session, system)]


@router.post("")
async def create_topic(
    body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return (
        await svc.create_topic(
            session,
            user.id,
            body.get("slug", ""),
            body.get("name", ""),
            system=str(body.get("system", "")),
            config=body.get("config") if isinstance(body.get("config"), dict) else None,
        )
    ).public()


@router.get("/{topic_slug}")
async def get_topic(topic_slug: str, session=Depends(get_session), user=Depends(current_user)):
    return (await svc.get_topic(session, topic_slug)).public()  # type: ignore[union-attr]


@router.put("/{topic_slug}")
async def update_topic(
    topic_slug: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return (await svc.update_topic(session, topic_slug, body)).public()


@router.put("/{topic_slug}/config")
async def configure_topic(
    topic_slug: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    """W7: partycje, retencja, cleanup.policy, schemat, DLT/retry, stan (W5), symulacja odrzuceń."""
    return (await svc.configure_topic(session, topic_slug, body)).public()


@router.delete("/{topic_slug}")
async def delete_topic(topic_slug: str, session=Depends(get_session), user=Depends(current_user)):
    await svc.delete_topic(session, topic_slug)
    return {"ok": True}


@router.post("/{topic_slug}/publish")
async def publish(
    request: Request,
    topic_slug: str,
    body: dict[str, Any],
    session=Depends(get_session),
    user=Depends(current_user),
) -> dict[str, Any]:
    key = body.get("key")
    entry = await evlog.publish_event(
        session,
        topic_slug,
        body.get("payload", {}),
        source=_source(request, body),
        key=str(key) if key not in (None, "") else None,
        headers=body.get("headers") or {},
        partition=body.get("partition"),
    )
    return entry.public()


@router.get("/{topic_slug}/events")
async def events(
    topic_slug: str,
    limit: int = 100,
    offset: int = 0,
    session=Depends(get_session),
    user=Depends(current_user),
):
    return [e.public() for e in await evlog.topic_events(session, topic_slug, limit, offset)]


@router.get("/{topic_slug}/events/count")
async def events_count(topic_slug: str, session=Depends(get_session), user=Depends(current_user)):
    return {"total": await evlog.count_events(session, topic_slug)}


@router.delete("/{topic_slug}/events")
async def purge(topic_slug: str, session=Depends(get_session), user=Depends(current_user)):
    return {"purged": await evlog.purge(session, topic_slug)}


@router.get("/{topic_slug}/consume")
async def consume(
    request: Request,
    topic_slug: str,
    group: str,
    client: str = "",
    max: int = 100,
    reset: str = "earliest",
    session=Depends(get_session),
    user=Depends(current_user),
):
    """Odczyt jak `poll()` klienta tematów z auto-commit; klient = parametr albo adres IP."""
    return await consume_topic(
        session, topic_slug, group, _client(request, client), max_records=max, reset=reset
    )


@router.post("/{topic_slug}/nack")
async def nack(
    topic_slug: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return await nack_record(
        session,
        topic_slug,
        int(body.get("partition", 0)),
        int(body.get("offset", 0)),
        str(body.get("reason", "")),
    )


@router.get("/{topic_slug}/groups")
async def groups(topic_slug: str, session=Depends(get_session), user=Depends(current_user)):
    return await list_groups(session, topic_slug)


@router.post("/{topic_slug}/groups/{group}/reset")
async def reset_group(
    topic_slug: str,
    group: str,
    body: dict[str, Any],
    session=Depends(get_session),
    user=Depends(current_user),
):
    return await reset_offsets(
        session, topic_slug, group, body.get("to", "earliest"), body.get("partition")
    )


@router.post("/{topic_slug}/replay")
async def replay(
    topic_slug: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return await replay_records(session, topic_slug, body.get("ids") or None)
