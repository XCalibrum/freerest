"""Akceptacja fazy 1 na librdkafka (confluent-kafka): nowe wersje protokołu (flexible), idempotentny producent, gzip."""

import asyncio

import pytest
from httpx import AsyncClient

from modules.kafka_wire import KafkaWireServer

ck = pytest.importorskip("confluent_kafka")


@pytest.fixture
async def broker(client: AsyncClient):
    server = KafkaWireServer("127.0.0.1", 0, "127.0.0.1")
    await server.start()
    yield server
    await server.stop()


def _produce(bootstrap: str, topic: str, n: int, compression: str) -> list[tuple[int, int]]:
    delivered: list[tuple[int, int]] = []
    errors: list[str] = []
    producer = ck.Producer(
        {
            "bootstrap.servers": bootstrap,
            "enable.idempotence": True,
            "compression.type": compression,
            "message.timeout.ms": 8000,
        }
    )

    def done(err, msg):
        if err:
            errors.append(str(err))
        else:
            delivered.append((msg.partition(), msg.offset()))

    for i in range(n):
        producer.produce(
            topic, value=f'{{"i": {i}}}'.encode(), key=f"k{i % 2}".encode(), on_delivery=done
        )
    producer.flush(10)
    assert not errors, errors
    return delivered


def _consume(bootstrap: str, topic: str, partitions: int, n: int) -> list:
    consumer = ck.Consumer(
        {"bootstrap.servers": bootstrap, "group.id": "nieuzywana", "enable.auto.commit": False}
    )
    consumer.assign([ck.TopicPartition(topic, p, ck.OFFSET_BEGINNING) for p in range(partitions)])
    got = []
    try:
        for _ in range(40):
            if len(got) >= n:
                break
            msg = consumer.poll(0.5)
            if msg is not None and not msg.error():
                got.append(msg)
    finally:
        consumer.close()
    return got


@pytest.mark.parametrize("compression", ["none", "gzip"])
async def test_librdkafka_produkuje_i_czyta(
    client: AsyncClient, broker: KafkaWireServer, compression: str
) -> None:
    await client.post("/api/systems", json={"name": "bank"})
    await client.post("/api/topics", json={"slug": "przelewy", "system": "bank"})
    await client.put("/api/topics/przelewy/config", json={"partitions": 2})
    delivered = await asyncio.to_thread(_produce, broker.bootstrap, "przelewy", 6, compression)
    assert len(delivered) == 6
    log = (await client.get("/api/topics/przelewy/events")).json()
    assert sorted(e["payload"]["i"] for e in log) == list(range(6))
    got = await asyncio.to_thread(_consume, broker.bootstrap, "przelewy", 2, 6)
    assert sorted(m.value() for m in got) == sorted(f'{{"i":{i}}}'.encode() for i in range(6))
    # ten sam klucz zawsze na tej samej partycji
    by_key: dict[bytes, set[int]] = {}
    for m in got:
        by_key.setdefault(m.key(), set()).add(m.partition())
    assert all(len(p) == 1 for p in by_key.values())


def _group_consume(bootstrap: str, topic: str, group: str, n: int) -> list:
    consumer = ck.Consumer(
        {
            "bootstrap.servers": bootstrap,
            "group.id": group,
            "auto.offset.reset": "earliest",
            "session.timeout.ms": 6000,
            "heartbeat.interval.ms": 300,
        }
    )
    consumer.subscribe([topic])
    got = []
    try:
        for _ in range(60):
            if len(got) >= n:
                break
            msg = consumer.poll(0.5)
            if msg is not None and not msg.error():
                got.append(msg.value())
        consumer.commit(asynchronous=False)
    finally:
        consumer.close()
    return got


async def test_librdkafka_grupa_subskrybuje_i_zatwierdza(
    client: AsyncClient, broker: KafkaWireServer
) -> None:
    await client.post("/api/systems", json={"name": "bank"})
    await client.post("/api/topics", json={"slug": "salda", "system": "bank"})
    await client.put("/api/topics/salda/config", json={"partitions": 2})
    for i in range(4):
        await client.post("/api/topics/salda/publish", json={"payload": {"i": i}, "key": f"k{i}"})
    got = await asyncio.to_thread(_group_consume, broker.bootstrap, "salda", "rdk", 4)
    assert sorted(got) == sorted(f'{{"i":{i}}}'.encode() for i in range(4))
    g = next(
        x for x in (await client.get("/api/topics/salda/groups")).json() if x["group"] == "rdk"
    )
    assert g["lag"] == 0
