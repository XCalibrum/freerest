"""R20f: wejście łącznika z tematu i kolejki, odpowiedź na kanał odpowiedzi z tym samym `correlation_id`."""

import asyncio

import pytest
from aiokafka import AIOKafkaProducer
from httpx import AsyncClient

from app.core import db, listeners
from modules.connectors.tests.helpers import connector
from modules.connectors.transports import TargetResult
from modules.connectors.transports.registry import TRANSPORTS
from modules.events import publish_hub, topic_events
from modules.kafka_wire import KafkaWireServer
from modules.queues import queue_messages


class Fake:
    def __init__(self, result: TargetResult) -> None:
        self.result = result
        self.payloads: list = []

    async def call(self, target, payload, cred, timeout, ctx=None) -> TargetResult:
        self.payloads.append(payload)
        return self.result


ROUTE = {
    "request_mapping": [{"target": "body.nr", "source": "request.body.orderId"}],
    "response_mapping": [
        {"target": "status", "source": "response.body.state", "transform": [{"name": "upper"}]}
    ],
    "errors": [{"source": "c404", "target": "b404"}],
}
ERR_B = [
    {
        "id": "b404",
        "status": 404,
        "body": {"error": {"code": "order.not_found", "message": "Brak zamówienia"}},
    }
]


def _body(slug: str, svc: dict, op: dict) -> dict:
    return connector(
        name=slug,
        slug=slug,
        exposed=svc,
        exposed_op={**op, "errors": ERR_B},
        target_op={"errors": [{"id": "c404", "status": "404"}]},
        route=ROUTE,
    )


async def _setup(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, result: TargetResult
) -> Fake:
    fake = Fake(result)
    monkeypatch.setitem(TRANSPORTS, "rest", fake)
    await client.post("/api/systems", json={"name": "sklep"})
    for slug in ("zam-in", "zam-out", "zam-in.DLT"):
        assert (
            await client.post("/api/topics", json={"slug": slug, "system": "sklep"})
        ).status_code == 200
    for slug in ("kol-in", "kol-out"):
        assert (
            await client.post("/api/queues", json={"slug": slug, "system": "sklep"})
        ).status_code == 200
    kafka = _body("zam-k", {"kind": "kafka"}, {"topic": "zam-in", "reply_topic": "zam-out"})
    rabbit = _body(
        "zam-r",
        {"kind": "rabbit", "correlation": {"field": "meta.corr"}},
        {"queue": "kol-in", "reply_queue": "kol-out"},
    )
    for body in (kafka, rabbit):
        resp = await client.post("/api/connectors", json=body)
        assert resp.status_code == 201, resp.text
    return fake


async def _events(slug: str):
    async with db.holder.sessionmaker() as s:
        return await topic_events(s, slug)


async def test_temat_wejsciowy_odpowiedz_z_ta_sama_korelacja(
    client: AsyncClient, monkeypatch
) -> None:
    fake = await _setup(client, monkeypatch, TargetResult("ok", 200, body={"state": "przyjete"}))
    resp = await client.post(
        "/api/topics/zam-in/publish",
        json={"payload": {"orderId": 7}, "headers": {"correlation_id": "k-1"}},
    )
    assert resp.status_code == 200, resp.text
    assert fake.payloads == [{"nr": 7}]
    [reply] = await _events("zam-out")
    assert reply.payload_json == {"status": "PRZYJETE"}
    assert reply.headers_json["correlation_id"] == "k-1" and reply.headers_json["outcome"] == "ok"
    runs = (await client.get("/api/connectors/zam-k/runs")).json()
    assert runs[0]["source"] == "kafka" and runs[0]["correlation_id"] == "k-1"


async def test_temat_blad_c_zmapowany_na_temacie_odpowiedzi(
    client: AsyncClient, monkeypatch
) -> None:
    await _setup(client, monkeypatch, TargetResult("http_error", 404, body={}))
    await client.post(
        "/api/topics/zam-in/publish",
        json={"payload": {"orderId": 8}, "headers": {"correlation_id": "k-2"}},
    )
    [reply] = await _events("zam-out")
    assert reply.payload_json == {
        "error": {"code": "order.not_found", "message": "Brak zamówienia"}
    }
    assert reply.headers_json["correlation_id"] == "k-2" and reply.headers_json["status"] == "404"


async def test_bez_tematu_odpowiedzi_blad_do_dlt(client: AsyncClient, monkeypatch) -> None:
    await _setup(client, monkeypatch, TargetResult("timeout"))
    conn = (await client.get("/api/connectors/zam-k")).json()
    conn["exposed"]["services"][0]["operations"][0]["reply_topic"] = ""
    await client.patch("/api/connectors/zam-k", json={"exposed": conn["exposed"]})
    await client.post(
        "/api/topics/zam-in/publish",
        json={"payload": {"orderId": 9}, "headers": {"correlation_id": "k-3"}},
    )
    [dead] = await _events("zam-in.DLT")
    assert dead.payload_json["error"]["error"]["code"] == "connector.timeout"
    assert dead.headers_json["correlation_id"] == "k-3"


async def test_kolejka_wejsciowa_korelacja_w_polu(client: AsyncClient, monkeypatch) -> None:
    await _setup(client, monkeypatch, TargetResult("ok", 200, body={"state": "ok"}))
    resp = await client.post(
        "/api/queues/kol-in/messages", json={"payload": {"orderId": 1, "meta": {"corr": "q-1"}}}
    )
    assert resp.status_code == 200, resp.text
    async with db.holder.sessionmaker() as s:
        [reply] = await queue_messages(s, "kol-out")
        [incoming] = await queue_messages(s, "kol-in")
    assert reply.payload_json == {"status": "OK", "meta": {"corr": "q-1"}}
    assert reply.properties_json["correlation_id"] == "q-1"
    assert incoming.state == "acked" and incoming.consumer == "connector:zam-r"


async def test_kolejka_blad_c_na_kolejce_odpowiedzi(client: AsyncClient, monkeypatch) -> None:
    await _setup(client, monkeypatch, TargetResult("http_error", 404, body={}))
    await client.post(
        "/api/queues/kol-in/messages", json={"payload": {"orderId": 2, "meta": {"corr": "q-2"}}}
    )
    async with db.holder.sessionmaker() as s:
        [reply] = await queue_messages(s, "kol-out")
    assert reply.payload_json["error"]["code"] == "order.not_found"
    assert reply.payload_json["meta"]["corr"] == "q-2"


@pytest.fixture
async def kafka_broker(client: AsyncClient):
    server = KafkaWireServer("127.0.0.1", 0, "127.0.0.1")
    await server.start()
    yield server
    await server.stop()


async def test_natywny_klient_kafki_tez_uruchamia_lacznik(
    client: AsyncClient, monkeypatch, kafka_broker
) -> None:
    await _setup(client, monkeypatch, TargetResult("ok", 200, body={"state": "z-kafki"}))
    producer = AIOKafkaProducer(bootstrap_servers=kafka_broker.bootstrap)
    await producer.start()
    try:
        await producer.send_and_wait(
            "zam-in", b'{"orderId": 5}', headers=[("correlation_id", b"native-1")]
        )
    finally:
        await producer.stop()
    [reply] = await _events("zam-out")
    assert (
        reply.payload_json == {"status": "Z-KAFKI"}
        and reply.headers_json["correlation_id"] == "native-1"
    )


async def test_sluchacz_w_tle_nie_blokuje_publikacji(client: AsyncClient) -> None:
    listeners.set_inline(False)
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow(topic: str, message: dict) -> None:
        started.set()
        await release.wait()

    publish_hub.add(slow)
    try:
        await client.post("/api/systems", json={"name": "s"})
        await client.post("/api/topics", json={"slug": "t-bg", "system": "s"})
        resp = await client.post("/api/topics/t-bg/publish", json={"payload": {"a": 1}})
        assert resp.status_code == 200
        await asyncio.wait_for(started.wait(), 1)
        release.set()
        await publish_hub.drain()
    finally:
        publish_hub.remove(slow)
        listeners.set_inline(True)
