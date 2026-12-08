"""Zdarzenia brokerów w strumieniu na żywo: prawdziwe klienty aio-pika i aiokafka."""

import asyncio
import logging

import aio_pika
import pytest
from aiokafka import AIOKafkaConsumer
from httpx import AsyncClient

from app.core.brokerlog import KAFKA, note
from modules.amqp_wire import start_amqp, stop_amqp
from modules.kafka_wire import KafkaWireServer
from modules.livelog import LiveFeed, feed, install


@pytest.fixture(autouse=True)
def _clean_feed():
    feed.clear()
    yield
    feed.clear()


def _logs(level: str | None = None) -> list[dict]:
    rows = [e for e in feed.snapshot(limit=10_000) if e["kind"] == "log"]
    return [e for e in rows if level is None or e["level"] == level]


def test_handler_przenosi_klienta_kanal_i_szczegoly() -> None:
    target = LiveFeed()
    install(target)
    install(target)  # idempotentnie: jeden handler
    note(
        KAFKA,
        logging.INFO,
        "JoinGroup",
        client="kafka:c@1.2.3.4",
        channel="t",
        group="g",
        raw=b"\x01",
    )
    note(KAFKA, logging.DEBUG, "Fetch", client="kafka:c@1.2.3.4")
    info, debug = target.snapshot()
    assert info["kind"] == "log" and info["broker"] == "kafka" and info["level"] == "info"
    assert info["client"] == "kafka:c@1.2.3.4" and info["channel"] == "t"
    assert info["details"] == {"group": "g", "raw": "b'\\x01'"}
    assert debug["level"] == "debug" and debug["seq"] > info["seq"]


def test_rutyna_nie_wypycha_waznych_wpisow() -> None:
    target = LiveFeed()
    target.record_log("kafka", "info", "Nowe połączenie")
    for _ in range(600):  # więcej niż bufor `debug`
        target.record_log("kafka", "debug", "Fetch")
    rows = target.snapshot(limit=10_000)
    assert rows[0]["message"] == "Nowe połączenie"
    assert sum(1 for r in rows if r["level"] == "debug") == 500


async def test_rabbit_polaczenie_deklaracje_consume_nack(client: AsyncClient) -> None:
    server = await start_amqp("127.0.0.1", 0, "127.0.0.1")
    assert server is not None
    try:
        conn = await aio_pika.connect(
            server.url, client_properties={"connection_name": "sklep-app"}
        )
        channel = await conn.channel()
        queue = await channel.declare_queue("log-zamowienia", durable=True)
        await channel.default_exchange.publish(
            aio_pika.Message(b'{"id": 1}'), routing_key="log-zamowienia"
        )
        async with queue.iterator() as it:
            async for message in it:
                await message.nack(requeue=False)
                break
        await conn.close()
        for _ in range(100):  # broker sprząta połączenie w tle
            if not server.connections:
                break
            await asyncio.sleep(0.02)
    finally:
        await stop_amqp()

    messages = [e["message"] for e in _logs() if e["broker"] == "rabbit"]
    assert any(m.startswith("Połączono: sklep-app") for m in messages), messages
    assert any(m.startswith("queue.declare queue=log-zamowienia") for m in messages), messages
    assert any(m.startswith("basic.consume queue=log-zamowienia") for m in messages), messages
    nack = next(e for e in _logs() if e["message"].startswith("basic.nack"))
    assert nack["channel"] == "log-zamowienia" and "bez requeue" in nack["message"]
    assert any(m.startswith("Komunikat martwy (rejected)") for m in messages), messages
    assert any(m.startswith("Rozłączono sklep-app") for m in messages), messages
    assert all(
        e["client"].startswith("amqp:sklep-app@")
        for e in _logs()
        if e["message"].startswith("basic.")
    )
    deliver = [e for e in _logs("debug") if e["message"].startswith("basic.deliver")]
    assert deliver and deliver[0]["channel"] == "log-zamowienia"


async def test_rabbit_odmowa_logowania(client: AsyncClient) -> None:
    server = await start_amqp("127.0.0.1", 0, "127.0.0.1")
    assert server is not None
    try:
        with pytest.raises(aio_pika.exceptions.AMQPError):
            await aio_pika.connect(server.url.replace("guest:guest", "guest:zle"))
    finally:
        await stop_amqp()
    assert any("Odmowa logowania" in e["message"] for e in _logs("warning"))


async def test_kafka_polaczenie_grupa_i_bledy(client: AsyncClient) -> None:
    await client.post("/api/topics", json={"slug": "log-temat"})
    server = KafkaWireServer("127.0.0.1", 0, "127.0.0.1")
    await server.start()
    try:
        consumer = AIOKafkaConsumer(
            "log-temat",
            bootstrap_servers=server.bootstrap,
            group_id="log-grupa",
            client_id="sklep-consumer",
            auto_offset_reset="earliest",
        )
        await consumer.start()
        await consumer.getmany(timeout_ms=1000)
        await consumer.stop()
        await asyncio.sleep(0.1)
    finally:
        await server.stop()

    kafka = [e for e in _logs() if e["broker"] == "kafka"]
    messages = [e["message"] for e in kafka]
    assert "Nowe połączenie: sklep-consumer" in messages, messages
    join = next(e for e in kafka if e["message"].startswith("JoinGroup · grupa log-grupa"))
    assert join["level"] == "info" and "generacja" in join["message"]
    assert join["client"].startswith("kafka:sklep-consumer@")
    assert any(m.startswith("SyncGroup · grupa log-grupa") for m in messages), messages
    assert any(m.startswith("LeaveGroup · grupa log-grupa") for m in messages), messages
    assert any(e["details"].get("api") == "Fetch" for e in _logs("debug"))
