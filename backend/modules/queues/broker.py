"""Symulacja brokera Rabbit: routing przez exchange, limity kolejki, TTL, priorytety,
konsumpcja z ack/nack, dead-lettering z nagłówkiem `x-death`, replay i purge."""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select

from app.core.brokerlog import note
from app.core.errors import DomainError
from app.core.listeners import PublishHub
from app.core.redaction import redact
from modules.queues import service as defs
from modules.queues.models import BindingDef, QueueDef, QueueMessage
from modules.queues.ports import QueueTarget
from modules.queues.routing import binding_matches

log = logging.getLogger("freerest.queues")

PROPS = (
    "headers",
    "priority",
    "content_type",
    "correlation_id",
    "reply_to",
    "expiration",
    "message_id",
)


def _props(raw: dict[str, Any] | None, headers: dict[str, Any] | None = None) -> dict[str, Any]:
    props = {k: v for k, v in (raw or {}).items() if k in PROPS and v not in (None, "")}
    if headers:
        props["headers"] = {**(props.get("headers") or {}), **headers}
    props.setdefault("content_type", "application/json")
    return props


async def _route(
    session: Any, exchange: str, routing_key: str, headers: dict[str, Any]
) -> list[str]:
    if exchange == "":
        return [routing_key] if await defs.get_queue_by_slug(session, routing_key, False) else []
    ex = await defs.get_exchange(session, exchange)
    assert ex is not None
    bindings = await session.scalars(select(BindingDef).where(BindingDef.exchange == exchange))
    return sorted(
        {
            b.queue
            for b in bindings
            if binding_matches(ex.type, b.routing_key, b.arguments_json or {}, routing_key, headers)
        }
    )


async def _ready(session: Any, slug: str) -> list[QueueMessage]:
    return list(
        await session.scalars(
            select(QueueMessage)
            .where(QueueMessage.queue_slug == slug, QueueMessage.state == "ready")
            .order_by(QueueMessage.priority.desc(), QueueMessage.delivered_at)
        )
    )


async def dead_letter(session: Any, queue: QueueDef, msg: QueueMessage, reason: str) -> None:
    """Komunikat martwy: z `x-dead-letter-exchange` trafia dalej z wpisem `x-death`, inaczej znika."""
    msg.state, msg.reason = "dead", reason
    args = queue.arguments
    dlx = args.get("x-dead-letter-exchange")
    note(
        log,
        logging.INFO,
        f"Komunikat martwy ({reason})"
        + (f" → DLX „{dlx or '(domyślny)'}”" if dlx is not None else " — porzucony (brak DLX)"),
        channel=queue.slug,
        message_id=msg.id,
        reason=reason,
    )
    if "x-dead-letter-exchange" not in args:
        return
    headers = msg.headers
    deaths = list(headers.get("x-death") or [])
    entry = next((d for d in deaths if d["queue"] == queue.slug and d["reason"] == reason), None)
    if entry is not None:
        entry["count"] += 1
        deaths.remove(entry)
    else:
        entry = {
            "count": 1,
            "reason": reason,
            "queue": queue.slug,
            "exchange": msg.exchange,
            "routing-keys": [msg.routing_key],
            "time": datetime.now(UTC).isoformat(),
        }
    headers["x-death"] = [entry, *deaths]  # najnowsza śmierć pierwsza, jak w RabbitMQ
    headers.setdefault("x-first-death-queue", queue.slug)
    headers.setdefault("x-first-death-reason", reason)
    headers.setdefault("x-first-death-exchange", msg.exchange)
    if entry["count"] > 50:  # pętla DLX — broker by ją przerwał
        return
    props = {**(msg.properties_json or {}), "headers": headers}
    props.pop("expiration", None)  # RabbitMQ usuwa expiration przy dead-letteringu
    rk = args.get("x-dead-letter-routing-key") or msg.routing_key
    await route_and_store(
        session, args["x-dead-letter-exchange"], rk, msg.payload_json, props, f"dlx:{queue.slug}"
    )


async def expire(session: Any, queue: QueueDef) -> None:
    now = datetime.now(UTC)
    for msg in await _ready(session, queue.slug):
        if msg.expires_at is not None and msg.expires_at.replace(tzinfo=UTC) <= now:
            await dead_letter(session, queue, msg, "expired")
    await session.commit()


#: słuchacze publikacji do kolejek (łączniki R20): (kolejka, komunikat) po zapisaniu komunikatu
publish_hub = PublishHub("queues")


def add_publish_listener(listener) -> None:
    publish_hub.add(listener)


def _view(msg: QueueMessage) -> dict[str, Any]:
    props = dict(msg.properties_json or {})
    return {
        "id": msg.id,
        "payload": msg.payload_json,
        "headers": dict(props.get("headers") or {}),
        "properties": props,
        "source": msg.source,
        "exchange": msg.exchange,
        "routing_key": msg.routing_key,
    }


async def enqueue(
    session: Any,
    queue: QueueDef,
    payload: Any,
    props: dict[str, Any],
    exchange: str,
    routing_key: str,
    source: str,
) -> QueueMessage | None:
    """Umieszcza komunikat w kolejce zgodnie z jej argumentami. None = odrzucony (reject-publish)."""
    state = queue.config["state"]
    if state == "unavailable":
        raise DomainError("queues.unavailable", f"Kolejka „{queue.slug}” jest niedostępna.", 503)
    args = queue.arguments
    await expire(session, queue)
    ttl = [int(args["x-message-ttl"])] if "x-message-ttl" in args else []
    if str(props.get("expiration", "")).isdigit():
        ttl.append(int(props["expiration"]))
    max_priority = int(args.get("x-max-priority", 0))
    msg = QueueMessage(
        queue_slug=queue.slug,
        payload_json=payload,
        source=source,
        owner_id="system",
        exchange=exchange,
        routing_key=routing_key,
        properties_json=props,
        priority=min(int(props.get("priority") or 0), max_priority) if max_priority else 0,
        expires_at=datetime.now(UTC) + timedelta(milliseconds=min(ttl)) if ttl else None,
        state="held" if state == "paused" else "ready",
    )
    if "x-max-length" in args and msg.state == "ready":
        ready = await _ready(session, queue.slug)
        if len(ready) >= int(args["x-max-length"]):
            overflow = args.get("x-overflow", "drop-head")
            if overflow == "reject-publish":
                return None
            if overflow == "reject-publish-dlx":
                session.add(msg)
                await dead_letter(session, queue, msg, "maxlen")
                await session.commit()
                return msg
            oldest = sorted(ready, key=lambda m: m.delivered_at)[0]
            await dead_letter(session, queue, oldest, "maxlen")
    session.add(msg)
    await session.commit()
    if msg.state == "ready":
        await publish_hub.notify(queue.slug, _view(msg))
    return msg


async def route_and_store(
    session: Any,
    exchange: str,
    routing_key: str,
    payload: Any,
    props: dict[str, Any],
    source: str,
) -> list[QueueMessage]:
    stored = []
    for slug in await _route(session, exchange, routing_key, props.get("headers") or {}):
        queue = await defs.get_queue_by_slug(session, slug)
        assert queue is not None
        msg = await enqueue(session, queue, payload, props, exchange, routing_key, source)
        if msg is not None:
            stored.append(msg)
    return stored


async def publish_to_exchange(
    session: Any,
    exchange: str,
    routing_key: str,
    payload: Any,
    *,
    properties: dict[str, Any] | None = None,
    source: str = "",
) -> dict[str, Any]:
    """`basic.publish` na exchange: zwraca kolejki, do których trafił komunikat."""
    props = _props(properties)
    stored = await route_and_store(session, exchange, routing_key, payload, props, source)
    await defs.publisher.send(
        QueueTarget(name="", exchange=exchange, routing_key=routing_key), payload, props
    )
    return {"routed": [m.queue_slug for m in stored], "messages": [m.public() for m in stored]}


async def publish_message(
    session: Any,
    queue_slug: str,
    payload: Any,
    source: str = "",
    masked: set[str] | None = None,
    *,
    headers: dict[str, Any] | None = None,
    routing_key: str | None = None,
    properties: dict[str, Any] | None = None,
) -> QueueMessage:
    """Publikacja „na kolejkę”: przez jej exchange (jak producent) albo wprost (domyślny exchange)."""
    queue = await defs.get_queue_by_slug(session, queue_slug)
    assert queue is not None
    body = redact(payload, masked) if masked else payload
    props = _props(properties, headers)
    rk = routing_key or queue.routing_key or queue.slug
    if queue.exchange:
        stored = await route_and_store(session, queue.exchange, rk, body, props, source)
    else:
        msg = await enqueue(session, queue, body, props, "", queue.slug, source)
        stored = [msg] if msg is not None else []
    mine = next((m for m in stored if m.queue_slug == queue.slug), None)
    if mine is None:
        raise DomainError(
            "queues.rejected",
            "Serwer odrzucił komunikat (x-overflow=reject-publish albo brak bindingu).",
            status=409,
        )
    await defs.publisher.send(
        QueueTarget(
            name=queue.slug, exchange=queue.exchange, routing_key=rk, durable=queue.durable
        ),
        body,
        props,
    )
    return mine


async def release_held(session: Any, queue: QueueDef) -> int:
    held = list(
        await session.scalars(
            select(QueueMessage)
            .where(QueueMessage.queue_slug == queue.slug, QueueMessage.state == "held")
            .order_by(QueueMessage.delivered_at)
        )
    )
    for msg in held:
        msg.state = "ready" if queue.config["state"] == "ok" else "dropped"
    await session.commit()
    return len(held)
