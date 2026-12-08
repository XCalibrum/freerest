"""Dostarczanie komunikatów konsumentom AMQP: stan kanału, prefetch per konsument, `basic.deliver`
i `basic.get_ok` z nagłówkiem treści. Mieszane do `AmqpConnection`."""

import logging
from dataclasses import dataclass, field
from typing import Any

from app.core.brokerlog import RABBIT, note
from app.core.errors import DomainError
from app.core.payloads import from_payload
from modules.amqp_wire import ops
from modules.amqp_wire.codec import (
    FRAME_BODY,
    FRAME_HEADER,
    FRAME_METHOD,
    encode_header,
    encode_method,
    frame,
)

FRAME_MAX = 131072


@dataclass
class Consumer:
    tag: str
    queue: str
    no_ack: bool


@dataclass
class Channel:
    number: int
    prefetch: int = 0
    confirm: bool = False
    publish_seq: int = 0
    closing: bool = False
    consumers: dict[str, Consumer] = field(default_factory=dict)
    unacked: dict[int, tuple[str, str, str]] = field(
        default_factory=dict
    )  # tag → (kolejka, id, konsument)
    next_tag: int = 1
    pending: dict[str, Any] | None = None


class Delivery:
    channels: dict[int, Channel]
    server: Any
    source: str

    async def send(self, *frames: bytes) -> None:
        raise NotImplementedError

    # --- dostarczanie -------------------------------------------------------------------
    async def _deliver_loop(self) -> None:
        while True:
            delivered = 0
            for ch in list(self.channels.values()):
                if ch.closing:
                    continue
                for c in list(ch.consumers.values()):
                    delivered += await self.deliver(ch, c)
            if not delivered:
                await self.server.wait_for_data(0.1)

    async def deliver(self, ch: Channel, c: Consumer) -> int:
        room = (
            50
            if c.no_ack or not ch.prefetch
            else ch.prefetch - sum(1 for u in ch.unacked.values() if u[2] == c.tag)
        )
        if room <= 0:
            return 0
        try:
            messages, _ = await ops.fetch(c.queue, c.tag, self.source, room, c.no_ack)
        except (ops.ChannelError, DomainError):
            return 0
        for m in messages:
            if c.tag not in ch.consumers:  # anulowany w trakcie — oddaj
                await ops.settle(c.queue, m["id"], "requeue")
                continue
            tag = self.track(ch, c.queue, m["id"], c.tag, c.no_ack)
            await self.send_message(
                ch.number, "basic.deliver", m, consumer_tag=c.tag, delivery_tag=tag
            )
            note(
                RABBIT,
                logging.DEBUG,
                f"basic.deliver → {c.tag} delivery_tag={tag}"
                + (" (ponownie)" if m.get("redelivered") else ""),
                client=self.source,
                channel=c.queue,
                message_id=m["id"],
            )
        return len(messages)

    def track(self, ch: Channel, queue: str, message_id: str, consumer: str, no_ack: bool) -> int:
        tag = ch.next_tag
        ch.next_tag += 1
        if not no_ack:
            ch.unacked[tag] = (queue, message_id, consumer)
        return tag

    async def send_message(self, number: int, method: str, m: dict[str, Any], **extra: Any) -> None:
        body = from_payload(m["payload"]) or b""
        props = {**(m.get("properties") or {}), "delivery_mode": 2}
        frames = [
            frame(
                FRAME_METHOD,
                number,
                encode_method(
                    method,
                    redelivered=m.get("redelivered"),
                    exchange=m.get("exchange", ""),
                    routing_key=m.get("routing_key", ""),
                    **extra,
                ),
            ),
            frame(FRAME_HEADER, number, encode_header(len(body), props)),
        ]
        for i in range(0, len(body), FRAME_MAX - 8):
            frames.append(frame(FRAME_BODY, number, body[i : i + FRAME_MAX - 8]))
        await self.send(*frames)
