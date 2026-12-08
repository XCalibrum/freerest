"""Akceptacja fazy 1: prawdziwy klient aiokafka rozmawia z freerest jak z brokerem."""

import json

import pytest
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer, TopicPartition
from httpx import AsyncClient

from modules.kafka_wire import KafkaWireServer


@pytest.fixture
async def broker(client: AsyncClient):
    server = KafkaWireServer("127.0.0.1", 0, "127.0.0.1")
    await server.start()
    yield server
    await server.stop()


async def _topic(client: AsyncClient, slug: str, partitions: int = 3) -> None:
    await client.post("/api/systems", json={"name": "sklep"})
    resp = await client.post("/api/topics", json={"slug": slug, "system": "sklep"})
    assert resp.status_code == 200, resp.text
    resp = await client.put(f"/api/topics/{slug}/config", json={"partitions": partitions})
    assert resp.status_code == 200, resp.text


async def _read(broker: KafkaWireServer, topic: str, n: int) -> list:
    consumer = AIOKafkaConsumer(
        topic, bootstrap_servers=broker.bootstrap, auto_offset_reset="earliest", group_id=None
    )
    await consumer.start()
    got = []
    try:
        while len(got) < n:
            batch = await consumer.getmany(timeout_ms=2000)
            if not batch:
                break
            for records in batch.values():
                got += records
    finally:
        await consumer.stop()
    return got


async def test_producent_i_konsument_aiokafka(client: AsyncClient, broker: KafkaWireServer) -> None:
    await _topic(client, "zamowienia")
    producer = AIOKafkaProducer(bootstrap_servers=broker.bootstrap)
    await producer.start()
    try:
        meta = await producer.send_and_wait(
            "zamowienia", b'{"id": 1, "kwota": 10.5}', key=b"klient-7", headers=[("trace", b"abc")]
        )
        same_key = await producer.send_and_wait("zamowienia", b'{"id": 2}', key=b"klient-7")
        await producer.send_and_wait("zamowienia", b"zwykly tekst", partition=0)
        await producer.send_and_wait("zamowienia", bytes([0, 255, 1]), partition=0)
    finally:
        await producer.stop()
    assert meta.topic == "zamowienia" and meta.offset == 0
    assert same_key.partition == meta.partition  # ten sam klucz → ta sama partycja

    # zapis widać w logu freerest (UI / HTTP API) z kluczem, nagłówkiem i źródłem
    log = (await client.get("/api/topics/zamowienia/events")).json()
    first = next(e for e in log if e["payload"] == {"id": 1, "kwota": 10.5})
    assert first["key"] == "klient-7" and first["headers"] == {"trace": "abc"}
    assert first["source"].startswith("kafka:")

    got = await _read(broker, "zamowienia", 4)
    values = sorted(r.value for r in got)
    assert values == sorted(
        [b'{"id":1,"kwota":10.5}', b'{"id":2}', b"zwykly tekst", bytes([0, 255, 1])]
    )
    rec = next(r for r in got if r.key == b"klient-7" and r.offset == 0)
    assert dict(rec.headers) == {"trace": b"abc"}


async def test_publikacja_z_http_widoczna_dla_konsumenta(
    client: AsyncClient, broker: KafkaWireServer
) -> None:
    await _topic(client, "decyzje", partitions=1)
    resp = await client.post(
        "/api/topics/decyzje/publish", json={"payload": {"ok": True}, "key": "k1"}
    )
    assert resp.status_code == 200, resp.text
    got = await _read(broker, "decyzje", 1)
    assert [json.loads(r.value) for r in got] == [{"ok": True}]
    assert got[0].key == b"k1"


async def test_offsety_i_nieznany_temat(client: AsyncClient, broker: KafkaWireServer) -> None:
    await _topic(client, "log", partitions=1)
    for i in range(3):
        await client.post("/api/topics/log/publish", json={"payload": {"i": i}})
    consumer = AIOKafkaConsumer(bootstrap_servers=broker.bootstrap)
    await consumer.start()
    try:
        tp = TopicPartition("log", 0)
        assert (await consumer.beginning_offsets([tp]))[tp] == 0
        assert (await consumer.end_offsets([tp]))[tp] == 3
        topics = await consumer.topics()
        assert "log" in topics and "brak-tematu" not in topics
    finally:
        await consumer.stop()


async def test_kontrakt_systemu_podaje_bootstrap_dzialajacego_brokera(client: AsyncClient) -> None:
    from modules.kafka_wire import start_kafka, stop_kafka

    server = await start_kafka("127.0.0.1", 0, "freerest.lan")
    assert server is not None
    try:
        await client.post("/api/systems", json={"name": "sklep"})
        brokers = (await client.get("/api/systems/sklep/access")).json()["brokers"]
        assert brokers["kafka"] == f"freerest.lan:{server.port}" and brokers["kafka_error"] == ""
    finally:
        await stop_kafka()


async def test_zajety_port_nie_zatrzymuje_api(client: AsyncClient) -> None:
    from modules.kafka_wire import KafkaWireServer, start_kafka, stop_kafka

    first = await start_kafka("127.0.0.1", 0, "h")
    assert first is not None
    try:
        assert await start_kafka("127.0.0.1", first.port, "h") is None
        assert "zajęty" in KafkaWireServer.start_error
    finally:
        KafkaWireServer.running = first
        await stop_kafka()
        KafkaWireServer.start_error = ""


async def test_ponawia_bind_az_port_sie_zwolni() -> None:
    """Po `--reload` stary worker chwilę trzyma port — `retry_for` czeka, aż się zwolni."""
    import asyncio

    from modules.kafka_wire import KafkaWireServer, start_kafka, stop_kafka

    first = await start_kafka("127.0.0.1", 0, "h")
    assert first is not None
    port = first.port

    async def release() -> None:
        await asyncio.sleep(0.3)
        await first.stop()

    releaser = asyncio.create_task(release())
    try:
        second = await start_kafka("127.0.0.1", port, "h", retry_for=5)
        assert second is not None and second.port == port
        assert KafkaWireServer.start_error == ""
    finally:
        await releaser
        await stop_kafka()
