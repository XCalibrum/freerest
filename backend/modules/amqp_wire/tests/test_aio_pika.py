"""Akceptacja fazy 3: prawdziwy klient aio-pika rozmawia z freerest jak z RabbitMQ."""

import asyncio
import json

import aio_pika
import pytest
from httpx import AsyncClient

from modules.amqp_wire import AmqpWireServer, start_amqp, stop_amqp


@pytest.fixture
async def broker(client: AsyncClient):
    server = await start_amqp("127.0.0.1", 0, "127.0.0.1")
    assert server is not None
    yield server
    await stop_amqp()


async def _get(
    queue: aio_pika.abc.AbstractQueue, tries: int = 30
) -> aio_pika.abc.AbstractIncomingMessage:
    for _ in range(tries):
        msg = await queue.get(fail=False)
        if msg is not None:
            return msg
        await asyncio.sleep(0.05)
    raise AssertionError("brak komunikatu")


async def test_deklaracja_publikacja_i_konsumpcja(
    client: AsyncClient, broker: AmqpWireServer
) -> None:
    conn = await aio_pika.connect_robust(broker.url)
    try:
        channel = await conn.channel(publisher_confirms=True)
        exchange = await channel.declare_exchange("zamowienia", aio_pika.ExchangeType.TOPIC)
        queue = await channel.declare_queue(
            "zamowienia-pl", durable=True, arguments={"x-max-priority": 5}
        )
        await queue.bind(exchange, routing_key="zamowienie.*.pl")
        await exchange.publish(
            aio_pika.Message(
                b'{"id": 7}', headers={"kraj": "pl"}, correlation_id="c-1", priority=3
            ),
            routing_key="zamowienie.nowe.pl",
        )
        # widoczne w freerest: kolejka, binding, komunikat z właściwościami i źródłem
        q = next(
            x for x in (await client.get("/api/queues")).json() if x["slug"] == "zamowienia-pl"
        )
        assert q["arguments"]["x-max-priority"] == 5
        log = (await client.get("/api/queues/zamowienia-pl/messages")).json()
        assert log[0]["payload"] == {"id": 7} and log[0]["source"].startswith("amqp:")
        assert log[0]["properties"]["correlation_id"] == "c-1"

        got: list[aio_pika.abc.AbstractIncomingMessage] = []
        async with queue.iterator() as it:
            async for message in it:
                got.append(message)
                await message.ack()
                break
        assert json.loads(got[0].body) == {"id": 7}
        assert got[0].headers["kraj"] == "pl" and got[0].correlation_id == "c-1"
        assert got[0].routing_key == "zamowienie.nowe.pl" and got[0].exchange == "zamowienia"
        stats = (await client.get("/api/queues/zamowienia-pl/stats")).json()
        assert stats["ready"] == 0 and stats["unacked"] == 0
    finally:
        await conn.close()


async def test_nack_bez_requeue_trafia_do_dlq_z_x_death(
    client: AsyncClient, broker: AmqpWireServer
) -> None:
    await client.post("/api/systems", json={"name": "sklep"})
    resp = await client.post("/api/queues", json={"slug": "platnosci", "system": "sklep"})
    assert resp.status_code == 200, resp.text
    assert (await client.post("/api/queues/platnosci/dlq")).status_code == 200
    conn = await aio_pika.connect_robust(broker.url)
    try:
        channel = await conn.channel()
        await channel.default_exchange.publish(
            aio_pika.Message(b'{"kwota": 10}'), routing_key="platnosci"
        )
        queue = await channel.declare_queue("platnosci", passive=True)
        msg = await _get(queue)
        await msg.reject(requeue=False)
        dlq = await channel.declare_queue("platnosci.dlq", passive=True)
        dead = await _get(dlq)
        assert dead.headers["x-death"][0]["reason"] == "rejected"
        assert dead.headers["x-death"][0]["queue"] == "platnosci"
        await dead.ack()
    finally:
        await conn.close()


async def test_publikacja_z_http_i_requeue(client: AsyncClient, broker: AmqpWireServer) -> None:
    await client.post("/api/systems", json={"name": "s"})
    await client.post("/api/queues", json={"slug": "maile", "system": "s"})
    await client.post("/api/queues/maile/messages", json={"payload": {"do": "a@b"}})
    conn = await aio_pika.connect_robust(broker.url)
    try:
        channel = await conn.channel()
        await channel.set_qos(prefetch_count=1)
        queue = await channel.declare_queue("maile", passive=True)
        first = await _get(queue)
        assert json.loads(first.body) == {"do": "a@b"} and not first.redelivered
        await first.nack(requeue=True)
        again = await _get(queue)
        assert again.redelivered
        await again.ack()
    finally:
        await conn.close()


async def test_bledy_jak_w_rabbicie(client: AsyncClient, broker: AmqpWireServer) -> None:
    conn = await aio_pika.connect_robust(broker.url)
    try:
        channel = await conn.channel()
        with pytest.raises(aio_pika.exceptions.ChannelNotFoundEntity):
            await channel.declare_queue("nie-ma", passive=True)
        channel = await conn.channel()
        await channel.declare_queue("ttl", arguments={"x-message-ttl": 1000})
        with pytest.raises(aio_pika.exceptions.ChannelPreconditionFailed):
            await channel.declare_queue("ttl", arguments={"x-message-ttl": 2000})
    finally:
        await conn.close()
    with pytest.raises(aio_pika.exceptions.ProbableAuthenticationError):
        await aio_pika.connect(broker.url.replace("guest:guest", "guest:zle"))


async def test_wstrzymana_kolejka_nie_wydaje(client: AsyncClient, broker: AmqpWireServer) -> None:
    await client.post("/api/systems", json={"name": "s"})
    await client.post("/api/queues", json={"slug": "pauza", "system": "s"})
    await client.put("/api/queues/pauza/config", json={"state": "paused"})
    conn = await aio_pika.connect_robust(broker.url)
    try:
        channel = await conn.channel()
        await channel.default_exchange.publish(aio_pika.Message(b"{}"), routing_key="pauza")
        queue = await channel.declare_queue("pauza", passive=True)
        assert await queue.get(fail=False) is None
        await client.put("/api/queues/pauza/config", json={"state": "ok"})
        assert (await _get(queue)).body == b"{}"
    finally:
        await conn.close()
