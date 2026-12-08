"""Obsługa metod AMQP na kanale: channel.*, exchange.*, queue.*, basic.*, confirm.select."""

import uuid
from typing import Any

from modules.amqp_wire import ops
from modules.amqp_wire.connection import AmqpConnection
from modules.amqp_wire.delivery import Channel, Consumer

NOT_IMPLEMENTED = 540


async def handle_method(
    conn: AmqpConnection, number: int, ch: Channel | None, name: str, args: dict[str, Any]
) -> None:
    if name == "channel.open":
        conn.channels[number] = Channel(number)
        await conn.method(number, "channel.open_ok")
        return
    assert ch is not None
    handler = HANDLERS.get(name)
    if handler is None:
        raise ops.ChannelError(
            NOT_IMPLEMENTED, f"NOT_IMPLEMENTED - {name} nie jest obsługiwane przez freerest"
        )
    await handler(conn, ch, args)


async def _reply(
    conn: AmqpConnection, ch: Channel, args: dict[str, Any], name: str, **values: Any
) -> None:
    if not args.get("no_wait"):
        await conn.method(ch.number, name, **values)


async def channel_close(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    await conn._release(ch)
    await conn.method(ch.number, "channel.close_ok")


async def channel_close_ok(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    await conn._release(ch)  # potwierdzenie zamknięcia zainicjowanego przez broker (błąd kanału)


async def channel_flow(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    await conn.method(ch.number, "channel.flow_ok", active=args["active"])


async def exchange_declare(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    await ops.declare_exchange(args)
    await _reply(conn, ch, args, "exchange.declare_ok")


async def exchange_delete(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    await ops.delete_exchange_named(args["exchange"])
    await _reply(conn, ch, args, "exchange.delete_ok")


async def queue_declare(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    name, count = await ops.declare_queue(args, 0)
    if args.get("exclusive") and not args.get("passive"):
        conn.exclusive.add(name)
    if args.get("auto_delete") and not args.get("passive"):
        conn.server.auto_delete.add(name)
    consumers = conn.server.consumer_count.get(name, 0)
    await _reply(
        conn,
        ch,
        args,
        "queue.declare_ok",
        queue=name,
        message_count=count,
        consumer_count=consumers,
    )


async def queue_bind(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    await ops.bind(
        args["queue"], args["exchange"], args["routing_key"], args.get("arguments") or {}
    )
    await _reply(conn, ch, args, "queue.bind_ok")


async def queue_unbind(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    await ops.unbind(args["queue"], args["exchange"], args["routing_key"])
    await conn.method(ch.number, "queue.unbind_ok")


async def queue_purge(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    count = await ops.purge_queue(args["queue"])
    await _reply(conn, ch, args, "queue.purge_ok", message_count=count)


async def queue_delete(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    if args.get("if_unused") and conn.server.consumer_count.get(args["queue"]):
        raise ops.ChannelError(
            ops.PRECONDITION_FAILED, f"PRECONDITION_FAILED - queue '{args['queue']}' in use"
        )
    count = await ops.delete_queue_named(args["queue"], if_empty=bool(args.get("if_empty")))
    conn.exclusive.discard(args["queue"])
    await _reply(conn, ch, args, "queue.delete_ok", message_count=count)


async def basic_qos(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    ch.prefetch = args["prefetch_count"]
    await conn.method(ch.number, "basic.qos_ok")


async def basic_consume(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    if not await ops.queue_exists(args["queue"]):
        raise ops.ChannelError(
            ops.NOT_FOUND, f"NOT_FOUND - no queue '{args['queue']}' in vhost '/'"
        )
    tag = args["consumer_tag"] or f"amq.ctag-{uuid.uuid4().hex[:22]}"
    if tag in ch.consumers:
        raise ops.ChannelError(530, f"NOT_ALLOWED - attempt to reuse consumer tag '{tag}'")
    await _reply(conn, ch, args, "basic.consume_ok", consumer_tag=tag)
    ch.consumers[tag] = Consumer(tag, args["queue"], bool(args["no_ack"]))
    conn.server.consumer_count[args["queue"]] = conn.server.consumer_count.get(args["queue"], 0) + 1
    conn.server.wake()


async def basic_cancel(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    await conn._drop_consumer(ch, args["consumer_tag"])
    await _reply(conn, ch, args, "basic.cancel_ok", consumer_tag=args["consumer_tag"])


async def basic_publish(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    ch.pending = {
        "exchange": args["exchange"],
        "routing_key": args["routing_key"],
        "mandatory": args["mandatory"],
    }


async def basic_get(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    messages, left = await ops.fetch(
        args["queue"], f"get-{conn.peer}-{ch.number}", conn.source, 1, bool(args["no_ack"])
    )
    if not messages:
        await conn.method(ch.number, "basic.get_empty")
        return
    m = messages[0]
    tag = conn.track(ch, args["queue"], m["id"], "", bool(args["no_ack"]))
    await conn.send_message(ch.number, "basic.get_ok", m, delivery_tag=tag, message_count=left)


def _tags(ch: Channel, tag: int, multiple: bool) -> list[int]:
    if multiple:
        return sorted(t for t in ch.unacked if tag == 0 or t <= tag)
    if tag not in ch.unacked:
        raise ops.ChannelError(
            ops.PRECONDITION_FAILED, f"PRECONDITION_FAILED - unknown delivery tag {tag}"
        )
    return [tag]


async def _settle(
    conn: AmqpConnection, ch: Channel, tag: int, multiple: bool, outcome: str
) -> None:
    for t in _tags(ch, tag, multiple):
        queue, mid, _ = ch.unacked.pop(t)
        await ops.settle(queue, mid, outcome)
    conn.server.wake()


async def basic_ack(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    await _settle(conn, ch, args["delivery_tag"], args["multiple"], "ack")


async def basic_nack(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    await _settle(
        conn, ch, args["delivery_tag"], args["multiple"], "requeue" if args["requeue"] else "reject"
    )


async def basic_reject(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    await _settle(conn, ch, args["delivery_tag"], False, "requeue" if args["requeue"] else "reject")


async def basic_recover(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    await _settle(conn, ch, 0, True, "requeue")
    await conn.method(ch.number, "basic.recover_ok")


async def confirm_select(conn: AmqpConnection, ch: Channel, args: dict[str, Any]) -> None:
    ch.confirm = True
    await _reply(conn, ch, args, "confirm.select_ok")


HANDLERS = {
    "channel.close": channel_close,
    "channel.close_ok": channel_close_ok,
    "channel.flow": channel_flow,
    "exchange.declare": exchange_declare,
    "exchange.delete": exchange_delete,
    "queue.declare": queue_declare,
    "queue.bind": queue_bind,
    "queue.unbind": queue_unbind,
    "queue.purge": queue_purge,
    "queue.delete": queue_delete,
    "basic.qos": basic_qos,
    "basic.consume": basic_consume,
    "basic.cancel": basic_cancel,
    "basic.publish": basic_publish,
    "basic.get": basic_get,
    "basic.ack": basic_ack,
    "basic.nack": basic_nack,
    "basic.reject": basic_reject,
    "basic.recover": basic_recover,
    "basic.recover_async": basic_recover,
    "confirm.select": confirm_select,
}
