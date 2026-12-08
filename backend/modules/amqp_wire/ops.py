"""Operacje AMQP na stanie `queues` — każda w osobnej sesji bazy. Błąd, który w RabbitMQ zamyka kanał,
to `ChannelError(kod, tekst)`: 404 NOT_FOUND, 403 ACCESS_REFUSED, 406 PRECONDITION_FAILED, 405 RESOURCE_LOCKED."""

import re
import uuid
from typing import Any

from sqlalchemy import select

from app.core import db as dbmod
from app.core.errors import DomainError, ValidationFailed
from app.core.payloads import to_payload
from modules.queues import (
    BindingDef,
    QueueMessage,
    ack,
    consume,
    create_binding,
    create_queue,
    delete_binding,
    delete_exchange,
    delete_queue,
    ensure_exchange,
    get_exchange,
    get_queue_by_slug,
    nack,
    publish_to_exchange,
    purge,
)

NOT_FOUND, ACCESS_REFUSED, PRECONDITION_FAILED, NO_ROUTE = 404, 403, 406, 312
PROPS = (
    "content_type",
    "headers",
    "priority",
    "correlation_id",
    "reply_to",
    "expiration",
    "message_id",
)


class ChannelError(Exception):
    def __init__(self, code: int, text: str) -> None:
        super().__init__(text)
        self.code, self.text = code, text


def _plain(value: Any) -> Any:
    """Wartości tablic AMQP → JSON (bajty jako tekst)."""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


async def _ready_count(session: Any, slug: str) -> int:
    rows = await session.scalars(
        select(QueueMessage.id).where(
            QueueMessage.queue_slug == slug, QueueMessage.state == "ready"
        )
    )
    return len(list(rows))


async def declare_queue(args: dict[str, Any], consumers: int) -> tuple[str, int]:
    """`queue.declare`: istniejąca kolejka → liczniki; argumenty podane przez klienta muszą się zgadzać."""
    name = args["queue"] or f"amq.gen-{uuid.uuid4().hex[:22]}"
    wanted = {k: _plain(v) for k, v in (args.get("arguments") or {}).items()}
    async with dbmod.holder.sessionmaker() as session:
        queue = await get_queue_by_slug(session, name, required=False)
        if queue is None and args.get("passive"):
            raise ChannelError(NOT_FOUND, f"NOT_FOUND - no queue '{name}' in vhost '/'")
        if queue is not None:
            for key, value in wanted.items():
                if key in queue.arguments and str(queue.arguments[key]) != str(value):
                    raise ChannelError(
                        PRECONDITION_FAILED,
                        f"PRECONDITION_FAILED - inequivalent arg '{key}' for queue '{name}': "
                        f"received {value!r} but current is {queue.arguments[key]!r}",
                    )
            return name, await _ready_count(session, name)
        body = {
            "slug": name,
            "durable": bool(args.get("durable")),
            "exclusive": bool(args.get("exclusive")),
            "auto_delete": bool(args.get("auto_delete")),
            "queue_type": str(wanted.pop("x-queue-type", "classic")),
            "arguments": wanted,
        }
        for _ in range(
            len(wanted) + 1
        ):  # argumenty spoza symulacji pomijamy (jak nieznane x-* w Rabbicie)
            try:
                await create_queue(session, "system", body, raw_slug=True)
                break
            except ValidationFailed as exc:
                await session.rollback()
                dropped = {
                    m.group(1)
                    for i in exc.issues
                    if (m := re.match(r"(\S+): argument nieobsługiwany", i))
                }
                if not dropped:
                    raise ChannelError(PRECONDITION_FAILED, "; ".join(exc.issues)) from exc
                body["arguments"] = {k: v for k, v in body["arguments"].items() if k not in dropped}
        return name, 0


async def declare_exchange(args: dict[str, Any]) -> None:
    name = args["exchange"]
    async with dbmod.holder.sessionmaker() as session:
        existing = await get_exchange(session, name, required=False)
        if args.get("passive"):
            if existing is None:
                raise ChannelError(NOT_FOUND, f"NOT_FOUND - no exchange '{name}' in vhost '/'")
            return
        if name.startswith("amq."):
            raise ChannelError(
                ACCESS_REFUSED,
                f"ACCESS_REFUSED - exchange name '{name}' contains reserved prefix 'amq.*'",
            )
        try:
            await ensure_exchange(
                session,
                "system",
                {
                    "name": name,
                    "type": args["type"] or "direct",
                    "durable": args.get("durable"),
                    "auto_delete": args.get("auto_delete"),
                },
            )
        except DomainError as exc:
            raise ChannelError(PRECONDITION_FAILED, f"PRECONDITION_FAILED - {exc.message}") from exc


async def delete_exchange_named(name: str) -> None:
    async with dbmod.holder.sessionmaker() as session:
        if await get_exchange(session, name, required=False) is None:
            raise ChannelError(NOT_FOUND, f"NOT_FOUND - no exchange '{name}' in vhost '/'")
        await delete_exchange(session, name)


async def bind(queue: str, exchange: str, routing_key: str, arguments: dict[str, Any]) -> None:
    if exchange == "":
        raise ChannelError(
            ACCESS_REFUSED, "ACCESS_REFUSED - operation not permitted on the default exchange"
        )
    async with dbmod.holder.sessionmaker() as session:
        try:
            await create_binding(session, "system", exchange, queue, routing_key, _plain(arguments))
        except DomainError as exc:
            raise ChannelError(NOT_FOUND, f"NOT_FOUND - {exc.message}") from exc


async def unbind(queue: str, exchange: str, routing_key: str) -> None:
    async with dbmod.holder.sessionmaker() as session:
        rows = await session.scalars(
            select(BindingDef).where(
                BindingDef.queue == queue,
                BindingDef.exchange == exchange,
                BindingDef.routing_key == routing_key,
            )
        )
        for b in list(rows):
            await delete_binding(session, b.id)


async def purge_queue(name: str) -> int:
    async with dbmod.holder.sessionmaker() as session:
        if await get_queue_by_slug(session, name, required=False) is None:
            raise ChannelError(NOT_FOUND, f"NOT_FOUND - no queue '{name}' in vhost '/'")
        return await purge(session, name)


async def delete_queue_named(name: str, if_empty: bool = False) -> int:
    async with dbmod.holder.sessionmaker() as session:
        queue = await get_queue_by_slug(session, name, required=False)
        if queue is None:
            return 0  # Rabbit: usunięcie nieistniejącej kolejki to sukces
        if queue.managed_object:
            raise ChannelError(
                ACCESS_REFUSED,
                f"ACCESS_REFUSED - kolejka '{name}' jest wygenerowana dla obiektu (usuń w freerest)",
            )
        count = await _ready_count(session, name)
        if if_empty and count:
            raise ChannelError(
                PRECONDITION_FAILED, f"PRECONDITION_FAILED - queue '{name}' not empty"
            )
        await delete_queue(session, queue.id, force=True)
        return count


async def publish(
    exchange: str, routing_key: str, props: dict[str, Any], body: bytes, source: str
) -> list[str]:
    """`basic.publish`: kolejki, do których trafił komunikat (pusta lista = brak trasy)."""
    properties = {k: _plain(props[k]) for k in PROPS if props.get(k) not in (None, "")}
    async with dbmod.holder.sessionmaker() as session:
        if exchange and await get_exchange(session, exchange, required=False) is None:
            raise ChannelError(NOT_FOUND, f"NOT_FOUND - no exchange '{exchange}' in vhost '/'")
        out = await publish_to_exchange(
            session, exchange, routing_key, to_payload(body), properties=properties, source=source
        )
        return out["routed"]


async def fetch(
    queue: str, tag: str, client: str, count: int, no_ack: bool
) -> tuple[list[dict[str, Any]], int]:
    """Komunikaty gotowe do wydania konsumentowi i liczba pozostałych (dla `basic.get_ok`)."""
    async with dbmod.holder.sessionmaker() as session:
        q = await get_queue_by_slug(session, queue, required=False)
        if q is None:
            raise ChannelError(NOT_FOUND, f"NOT_FOUND - no queue '{queue}' in vhost '/'")
        if q.config["state"] != "ok" or count <= 0:
            return [], 0
        out = await consume(session, queue, tag, client=client, count=count, auto_ack=no_ack)
        return out["messages"], await _ready_count(session, queue)


async def settle(queue: str, message_id: str, outcome: str) -> None:
    """`ack`, `requeue` albo `reject` (bez requeue → DLX z powodem „rejected”)."""
    async with dbmod.holder.sessionmaker() as session:
        try:
            if outcome == "ack":
                await ack(session, queue, message_id)
            else:
                await nack(session, queue, message_id, requeue=outcome == "requeue")
        except DomainError:
            pass  # komunikat już rozliczony (np. kolejka usunięta albo purge) — jak w Rabbicie bez efektu


async def queue_exists(name: str) -> bool:
    async with dbmod.holder.sessionmaker() as session:
        return await get_queue_by_slug(session, name, required=False) is not None
