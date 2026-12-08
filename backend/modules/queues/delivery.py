"""Dostarczanie z kolejki Rabbit przez HTTP: konsumpcja z prefetch i priorytetem, ack/nack,
limit dostarczeń, symulowane odrzucenia, statystyki konsumentów, replay z DLQ i purge."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select

from app.core.channels import should_reject
from app.core.errors import DomainError
from modules.queues import service as defs
from modules.queues.broker import _ready, dead_letter, enqueue, expire
from modules.queues.models import QueueConsumer, QueueDef, QueueMessage


async def consume(
    session: Any,
    queue_slug: str,
    tag: str,
    client: str = "",
    count: int = 1,
    prefetch: int = 0,
    auto_ack: bool = False,
) -> dict[str, Any]:
    """`basic.get`/`basic.consume` przez HTTP: priorytet, prefetch, licznik dostarczeń, odrzucenia."""
    queue = await defs.get_queue_by_slug(session, queue_slug)
    assert queue is not None
    if queue.config["state"] == "unavailable":
        raise DomainError("queues.unavailable", "Kolejka jest niedostępna (awaria).", status=503)
    await expire(session, queue)
    consumer = await session.scalar(
        select(QueueConsumer).where(
            QueueConsumer.queue_slug == queue_slug, QueueConsumer.tag == tag
        )
    )
    if consumer is None:
        consumer = QueueConsumer(queue_slug=queue_slug, tag=tag, owner_id="system")
        session.add(consumer)
    consumer.client, consumer.prefetch, consumer.last_seen = client, prefetch, datetime.now(UTC)
    capacity = count
    if prefetch and not auto_ack:
        unacked = await session.scalars(
            select(QueueMessage.id).where(
                QueueMessage.queue_slug == queue_slug,
                QueueMessage.state == "unacked",
                QueueMessage.consumer == tag,
            )
        )
        capacity = min(count, max(0, prefetch - len(list(unacked))))
    out, dead = [], []
    limit = queue.arguments.get("x-delivery-limit")
    for msg in await _ready(session, queue_slug):
        if len(out) >= capacity:
            break
        msg.delivery_count += 1
        if limit is not None and msg.delivery_count > int(limit) + 1:
            await dead_letter(session, queue, msg, "delivery_limit")
            dead.append({"id": msg.id, "reason": "delivery_limit"})
            continue
        view = {"payload": msg.payload_json, "headers": msg.headers, "routing_key": msg.routing_key}
        if not queue.dead_letter_of and should_reject(queue.config["reject"], view, msg.id):
            await dead_letter(session, queue, msg, "rejected")
            dead.append({"id": msg.id, "reason": "rejected"})
            continue
        msg.consumer = tag
        msg.state = "acked" if auto_ack else "unacked"
        consumer.delivered += 1
        out.append(msg.public())
    await session.commit()
    return {"messages": out, "dead_lettered": dead}


async def _message(session: Any, queue_slug: str, message_id: str) -> tuple[QueueDef, QueueMessage]:
    queue = await defs.get_queue_by_slug(session, queue_slug)
    msg = await session.get(QueueMessage, message_id)
    if queue is None or msg is None or msg.queue_slug != queue_slug:
        raise DomainError("queues.message_not_found", "Nie ma takiego komunikatu.", status=404)
    if msg.state != "unacked":
        raise DomainError(
            "queues.not_unacked", "Komunikat nie czeka na potwierdzenie (PRECONDITION_FAILED).", 409
        )
    return queue, msg


async def ack(session: Any, queue_slug: str, message_id: str) -> dict[str, Any]:
    _, msg = await _message(session, queue_slug, message_id)
    msg.state = "acked"
    await session.commit()
    return msg.public()


async def nack(
    session: Any, queue_slug: str, message_id: str, requeue: bool = True
) -> dict[str, Any]:
    """`basic.nack`/`basic.reject`: requeue wraca na kolejkę, bez requeue → DLX („rejected”)."""
    queue, msg = await _message(session, queue_slug, message_id)
    if requeue:
        msg.state, msg.consumer = "ready", ""
    else:
        await dead_letter(session, queue, msg, "rejected")
    await session.commit()
    return msg.public()


async def stats(session: Any, queue_slug: str) -> dict[str, Any]:
    queue = await defs.get_queue_by_slug(session, queue_slug)
    assert queue is not None
    await expire(session, queue)
    rows = list(
        await session.scalars(select(QueueMessage).where(QueueMessage.queue_slug == queue_slug))
    )
    count = {s: sum(1 for m in rows if m.state == s) for s in ("ready", "unacked", "held", "dead")}
    consumers = await session.scalars(
        select(QueueConsumer)
        .where(QueueConsumer.queue_slug == queue_slug)
        .order_by(QueueConsumer.tag)
    )
    return {
        **count,
        "consumers": [
            {
                "tag": c.tag,
                "client": c.client,
                "prefetch": c.prefetch,
                "delivered": c.delivered,
                "unacked": sum(1 for m in rows if m.state == "unacked" and m.consumer == c.tag),
                "last_seen": c.last_seen.isoformat(),
            }
            for c in consumers
        ],
    }


async def replay(session: Any, queue_slug: str, ids: list[str] | None = None) -> dict[str, Any]:
    """Komunikaty z DLQ wracają do kolejki źródłowej (z zachowanym `x-death`)."""
    dlq = await defs.get_queue_by_slug(session, queue_slug)
    assert dlq is not None
    stmt = select(QueueMessage).where(
        QueueMessage.queue_slug == queue_slug, QueueMessage.state.in_(("ready", "unacked"))
    )
    if ids:
        stmt = stmt.where(QueueMessage.id.in_(ids))
    count = 0
    for msg in list(await session.scalars(stmt.order_by(QueueMessage.delivered_at))):
        origin = msg.headers.get("x-first-death-queue") or dlq.dead_letter_of
        target = await defs.get_queue_by_slug(session, origin, required=False) if origin else None
        if target is None:
            continue
        props = dict(msg.properties_json or {})
        await enqueue(
            session, target, msg.payload_json, props, "", target.slug, f"replay:{queue_slug}"
        )
        msg.state = "acked"
        count += 1
    await session.commit()
    return {"replayed": count}


async def purge(session: Any, queue_slug: str) -> int:
    """`queue.purge`: usuwa komunikaty gotowe (niepotwierdzone zostają, jak w RabbitMQ)."""
    await defs.get_queue_by_slug(session, queue_slug)
    ready = await _ready(session, queue_slug)
    for msg in ready:
        msg.state = "purged"
    await session.commit()
    return len(ready)


async def queue_messages(
    session: Any, queue_slug: str, limit: int = 100, offset: int = 0
) -> list[QueueMessage]:
    rows = await session.scalars(
        select(QueueMessage)
        .where(QueueMessage.queue_slug == queue_slug)
        .order_by(QueueMessage.delivered_at.desc())
        .offset(max(offset, 0))
        .limit(limit)
    )
    return list(rows)


async def count_messages(session: Any, queue_slug: str) -> int:
    """Liczba wiadomości kolejki (do stronicowania w UI)."""
    stmt = (
        select(func.count()).select_from(QueueMessage).where(QueueMessage.queue_slug == queue_slug)
    )
    return int(await session.scalar(stmt) or 0)
