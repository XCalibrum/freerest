"""Akceptacja fazy 2: grupy konsumentów na prawdziwych klientach (aiokafka, librdkafka)."""

import asyncio

import pytest
from aiokafka import AIOKafkaConsumer, TopicPartition
from aiokafka.admin import AIOKafkaAdminClient, NewTopic
from httpx import AsyncClient

from modules.kafka_wire import KafkaWireServer, start_kafka, stop_kafka


@pytest.fixture
async def broker(client: AsyncClient):
    server = await start_kafka("127.0.0.1", 0, "127.0.0.1")
    assert server is not None
    yield server
    await stop_kafka()


async def _topic(client: AsyncClient, slug: str, partitions: int, n: int) -> None:
    await client.post("/api/systems", json={"name": "sklep"})
    await client.post("/api/topics", json={"slug": slug, "system": "sklep"})
    await client.put(f"/api/topics/{slug}/config", json={"partitions": partitions})
    for i in range(n):
        await client.post(f"/api/topics/{slug}/publish", json={"payload": {"i": i}, "key": f"k{i}"})


def _consumer(broker: KafkaWireServer, topic: str, group: str, **kw) -> AIOKafkaConsumer:
    return AIOKafkaConsumer(
        topic,
        bootstrap_servers=broker.bootstrap,
        group_id=group,
        auto_offset_reset="earliest",
        enable_auto_commit=False,
        session_timeout_ms=6000,
        heartbeat_interval_ms=300,
        **kw,
    )


async def _drain(consumer: AIOKafkaConsumer, want: int, rounds: int = 15) -> list:
    got: list = []
    for _ in range(rounds):
        batch = await consumer.getmany(timeout_ms=400)
        for records in batch.values():
            got += records
        if len(got) >= want:
            break
    return got


async def test_grupa_commit_i_wznowienie_od_offsetu(
    client: AsyncClient, broker: KafkaWireServer
) -> None:
    await _topic(client, "platnosci", 2, 6)
    first = _consumer(broker, "platnosci", "ksiegowosc")
    await first.start()
    try:
        got = await _drain(first, 6)
        assert len(got) == 6
        await first.commit()
    finally:
        await first.stop()
    # UI widzi grupę z offsetami i zerowym lagiem, klient w „kto się łączy”
    groups = (await client.get("/api/topics/platnosci/groups")).json()
    g = next(x for x in groups if x["group"] == "ksiegowosc")
    assert g["lag"] == 0 and any(c.startswith("kafka:") for c in g["clients"])
    # nowe rekordy: kolejny konsument tej grupy czyta tylko je
    for i in range(6, 8):
        await client.post("/api/topics/platnosci/publish", json={"payload": {"i": i}})
    again = _consumer(broker, "platnosci", "ksiegowosc")
    await again.start()
    try:
        rest = await _drain(again, 2)
    finally:
        await again.stop()
    assert sorted(r.value for r in rest) == [b'{"i":6}', b'{"i":7}']


async def test_dwa_konsumenty_dziela_partycje(client: AsyncClient, broker: KafkaWireServer) -> None:
    await _topic(client, "zdarzenia", 4, 0)
    a = _consumer(broker, "zdarzenia", "para")
    b = _consumer(broker, "zdarzenia", "para")
    await a.start()
    await b.start()
    try:
        for _ in range(40):
            await asyncio.gather(a.getmany(timeout_ms=200), b.getmany(timeout_ms=200))
            pa, pb = a.assignment(), b.assignment()
            if len(pa) + len(pb) == 4 and pa and pb:
                break
        assert pa | pb == {TopicPartition("zdarzenia", p) for p in range(4)}
        assert not pa & pb
    finally:
        await b.stop()
    # po wyjściu drugiego pierwszy przejmuje wszystko
    for _ in range(40):
        await a.getmany(timeout_ms=200)
        if len(a.assignment()) == 4:
            break
    assert len(a.assignment()) == 4
    await a.stop()


async def test_reset_offsetu_z_ui_dla_podlaczonego_konsumenta(
    client: AsyncClient, broker: KafkaWireServer
) -> None:
    await _topic(client, "raporty", 1, 3)
    c = _consumer(broker, "raporty", "biuro")
    await c.start()
    try:
        assert len(await _drain(c, 3)) == 3
        await c.commit()
        resp = await client.post("/api/topics/raporty/groups/biuro/reset", json={"to": "earliest"})
        assert resp.status_code == 200, resp.text
        again = await _drain(c, 3, rounds=30)
        assert sorted(r.offset for r in again)[:3] == [0, 1, 2]
    finally:
        await c.stop()


async def test_admin_tworzy_temat_i_widzi_grupy(
    client: AsyncClient, broker: KafkaWireServer
) -> None:
    admin = AIOKafkaAdminClient(bootstrap_servers=broker.bootstrap)
    await admin.start()
    try:
        await admin.create_topics([NewTopic("z-admina", num_partitions=3, replication_factor=1)])
        topic = next(t for t in (await client.get("/api/topics")).json() if t["slug"] == "z-admina")
        assert topic["config"]["partitions"] == 3
        await client.post("/api/topics/z-admina/publish", json={"payload": {}})
        c = _consumer(broker, "z-admina", "admini")
        await c.start()
        await _drain(c, 1)
        await c.commit()
        groups = await admin.list_consumer_groups()
        assert ("admini", "consumer") in [(g[0], g[1]) for g in groups]
        await c.stop()
        await admin.delete_topics(["z-admina"])
        slugs = [t["slug"] for t in (await client.get("/api/topics")).json()]
        assert "z-admina" not in slugs
    finally:
        await admin.close()


async def test_ui_widzi_aktywna_grupe_przed_pierwszym_commitem(
    client: AsyncClient, broker: KafkaWireServer
) -> None:
    await _topic(client, "zamowienia", 2, 0)
    c = _consumer(broker, "zamowienia", "abpm")
    await c.start()
    try:
        for _ in range(30):
            if len(c.assignment()) == 2:
                break
            await c.getmany(timeout_ms=200)
        [group] = (await client.get("/api/topics/zamowienia/groups")).json()
        assert group["group"] == "abpm" and group["state"] == "Stable"
        assert group["members"] == 1 and group["last_seen"] is None
        assert [p["committed"] for p in group["partitions"]] == [None, None]
        resp = await client.post("/api/topics/zamowienia/groups/abpm/reset", json={"to": "latest"})
        assert resp.status_code == 200, resp.text
        assert [p["committed"] for p in resp.json()[0]["partitions"]] == [0, 0]
    finally:
        await c.stop()
    assert (await client.get("/api/topics/zamowienia/groups")).json()[0]["state"] in ("", "Empty")
