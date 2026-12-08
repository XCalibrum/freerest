"""API kolejek i exchange: definicje, konfiguracja brokera, bindingi, publikacja, konsumpcja."""

from typing import Any

from fastapi import APIRouter, Depends, Request

from app.core.db import get_session
from modules.identity import current_user
from modules.queues import broker as brk
from modules.queues import delivery as dlv
from modules.queues import service as svc


def _source(request: Request, body: dict[str, Any]) -> str:
    """Kto wysłał: wskazane źródło albo adres klienta."""
    return str(body.get("source", "")) or (request.client.host if request.client else "ui")


router = APIRouter(prefix="/api/queues", tags=["queues"])
exchanges = APIRouter(prefix="/api/exchanges", tags=["queues"])


@router.get("")
async def list_queues(system: str = "", session=Depends(get_session), user=Depends(current_user)):
    return [q.public() for q in await svc.list_queues(session, system)]


@router.post("")
async def create_queue(
    body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return (await svc.create_queue(session, user.id, body)).public()


@router.put("/{queue_id}")
async def update_queue(
    queue_id: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return (await svc.update_queue(session, queue_id, body)).public()


@router.put("/{queue_id}/config")
async def configure_queue(
    queue_id: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    """W7: durable/exclusive/auto-delete, argumenty `x-*`, stan (W5) i symulacja odrzuceń."""
    return (await svc.configure_queue(session, queue_id, body)).public()


@router.post("/{queue_id}/dlq")
async def create_dlq(queue_id: str, session=Depends(get_session), user=Depends(current_user)):
    return await svc.create_dlq(session, queue_id)


@router.delete("/{queue_id}")
async def delete_queue(queue_id: str, session=Depends(get_session), user=Depends(current_user)):
    await svc.delete_queue(session, queue_id)
    return {"ok": True}


@router.get("/{queue_slug}/bindings")
async def queue_bindings(queue_slug: str, session=Depends(get_session), user=Depends(current_user)):
    return [b.public() for b in await svc.list_bindings(session, queue=queue_slug)]


@router.post("/{queue_slug}/messages")
async def publish(
    request: Request,
    queue_slug: str,
    body: dict[str, Any],
    session=Depends(get_session),
    user=Depends(current_user),
) -> dict[str, Any]:
    entry = await brk.publish_message(
        session,
        queue_slug,
        body.get("payload", {}),
        source=_source(request, body),
        headers=body.get("headers") or None,
        routing_key=body.get("routing_key") or None,
        properties=body.get("properties") or None,
    )
    return entry.public()


@router.get("/{queue_slug}/messages")
async def messages(
    queue_slug: str,
    limit: int = 100,
    offset: int = 0,
    session=Depends(get_session),
    user=Depends(current_user),
):
    return [m.public() for m in await dlv.queue_messages(session, queue_slug, limit, offset)]


@router.get("/{queue_slug}/messages/count")
async def messages_count(queue_slug: str, session=Depends(get_session), user=Depends(current_user)):
    return {"total": await dlv.count_messages(session, queue_slug)}


@router.delete("/{queue_slug}/messages")
async def purge(queue_slug: str, session=Depends(get_session), user=Depends(current_user)):
    return {"purged": await dlv.purge(session, queue_slug)}


@router.post("/{queue_slug}/consume")
async def consume(
    request: Request,
    queue_slug: str,
    body: dict[str, Any],
    session=Depends(get_session),
    user=Depends(current_user),
):
    """Pobranie jak `basic.get` z prefetch; `auto_ack=false` wymaga ack/nack."""
    return await dlv.consume(
        session,
        queue_slug,
        str(body.get("consumer") or "http-consumer"),
        str(body.get("client") or (request.client.host if request.client else "")),
        count=int(body.get("count", 1)),
        prefetch=int(body.get("prefetch", 0)),
        auto_ack=bool(body.get("auto_ack", False)),
    )


@router.post("/{queue_slug}/messages/{message_id}/ack")
async def ack(
    queue_slug: str, message_id: str, session=Depends(get_session), user=Depends(current_user)
):
    return await dlv.ack(session, queue_slug, message_id)


@router.post("/{queue_slug}/messages/{message_id}/nack")
async def nack(
    queue_slug: str,
    message_id: str,
    body: dict[str, Any] | None = None,
    session=Depends(get_session),
    user=Depends(current_user),
):
    requeue = bool((body or {}).get("requeue", True))
    return await dlv.nack(session, queue_slug, message_id, requeue=requeue)


@router.get("/{queue_slug}/stats")
async def stats(queue_slug: str, session=Depends(get_session), user=Depends(current_user)):
    """Gotowe / niepotwierdzone / wstrzymane / martwe i lista konsumentów z prefetch."""
    return await dlv.stats(session, queue_slug)


@router.post("/{queue_slug}/replay")
async def replay(
    queue_slug: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return await dlv.replay(session, queue_slug, body.get("ids") or None)


@exchanges.get("")
async def list_exchanges(
    system: str = "", session=Depends(get_session), user=Depends(current_user)
):
    return [e.public() for e in await svc.list_exchanges(session, system)]


@exchanges.post("")
async def create_exchange(
    body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return (await svc.ensure_exchange(session, user.id, body)).public()


@exchanges.delete("/{name}")
async def delete_exchange(name: str, session=Depends(get_session), user=Depends(current_user)):
    await svc.delete_exchange(session, name)
    return {"ok": True}


@exchanges.get("/{name}/bindings")
async def exchange_bindings(name: str, session=Depends(get_session), user=Depends(current_user)):
    return [b.public() for b in await svc.list_bindings(session, exchange=name)]


@exchanges.post("/{name}/bindings")
async def create_binding(
    name: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    binding = await svc.create_binding(
        session,
        user.id,
        name,
        str(body.get("queue", "")),
        str(body.get("routing_key", "")),
        body.get("arguments") or None,
    )
    return binding.public()


@exchanges.delete("/bindings/{binding_id}")
async def delete_binding(binding_id: str, session=Depends(get_session), user=Depends(current_user)):
    await svc.delete_binding(session, binding_id)
    return {"ok": True}


@exchanges.post("/{name}/publish")
async def publish_to_exchange(
    request: Request,
    name: str,
    body: dict[str, Any],
    session=Depends(get_session),
    user=Depends(current_user),
):
    """`basic.publish`: routing według typu exchange i bindingów; zwraca kolejki docelowe."""
    return await brk.publish_to_exchange(
        session,
        name,
        str(body.get("routing_key", "")),
        body.get("payload", {}),
        properties={**(body.get("properties") or {}), "headers": body.get("headers") or {}},
        source=_source(request, body),
    )
