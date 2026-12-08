"""R20c: transporty Kafka i RabbitMQ: wbudowany broker (bez sieci), request-reply, zewnętrzny klient."""

import pytest
from httpx import AsyncClient

from app.core import db
from modules.amqp_wire import start_amqp, stop_amqp
from modules.connectors.transports.registry import TRANSPORTS
from modules.credentials import ResolvedCredential
from modules.events import publish_event, topic_events
from modules.kafka_wire import KafkaWireServer
from modules.queues import publish_message, queue_messages


async def _channels(client: AsyncClient) -> None:
    await client.post("/api/systems", json={"name": "bank"})
    for slug in ("zamowienia", "odpowiedzi"):
        resp = await client.post("/api/topics", json={"slug": slug, "system": "bank"})
        assert resp.status_code == 200, resp.text
    for slug in ("zlecenia", "zlecenia-odp"):
        resp = await client.post("/api/queues", json={"slug": slug, "system": "bank"})
        assert resp.status_code == 200, resp.text


async def kafka(target, payload, timeout=1.0, ctx=None, cred=None):
    return await TRANSPORTS["kafka"].call(
        {"internal": True, **target}, payload, cred, timeout, ctx or {}
    )


async def rabbit(target, payload, timeout=1.0, ctx=None, cred=None):
    return await TRANSPORTS["rabbit"].call(
        {"internal": True, **target}, payload, cred, timeout, ctx or {}
    )


async def test_kafka_wewnetrzny_publikacja_laduje_w_logu(client: AsyncClient) -> None:
    await _channels(client)
    res = await kafka(
        {"topic": "zamowienia", "key": "{{payload.klient}}", "headers": {"src": "crm"}},
        {"klient": "k7", "kwota": 10},
    )
    assert res.outcome == "ok" and res.status == 202
    assert res.body["topic"] == "zamowienia" and res.body["offset"] == 0
    async with db.holder.sessionmaker() as s:
        [event] = await topic_events(s, "zamowienia")
    assert event.key == "k7" and event.payload_json == {"klient": "k7", "kwota": 10}
    assert (
        event.headers_json["src"] == "crm"
        and event.headers_json["correlation_id"] == res.body["correlation_id"]
    )


async def test_kafka_request_reply_i_brak_odpowiedzi(client: AsyncClient) -> None:
    await _channels(client)
    async with db.holder.sessionmaker() as s:
        await publish_event(
            s, "odpowiedzi", {"status": "OK"}, "c", headers={"correlation_id": "abc"}
        )
    target = {"topic": "zamowienia", "reply": {"topic": "odpowiedzi"}}
    res = await kafka(target, {"id": 1}, ctx={"correlation_id": "abc"})
    assert res.outcome == "ok" and res.status == 200 and res.body == {"status": "OK"}
    async with db.holder.sessionmaker() as s:
        [sent] = await topic_events(s, "zamowienia")
    assert sent.headers_json["reply_to"] == "odpowiedzi"
    res = await kafka(target, {"id": 2}, timeout=0.3, ctx={"correlation_id": "nikt"})
    assert res.outcome == "timeout"


async def test_kafka_brak_tematu_to_odrzucenie(client: AsyncClient) -> None:
    res = await kafka({"topic": "nie-ma"}, {})
    assert res.outcome == "http_error" and res.status == 404


async def test_rabbit_wewnetrzny_kolejka_i_request_reply(client: AsyncClient) -> None:
    await _channels(client)
    res = await rabbit(
        {"routing_key": "zlecenia", "properties": {"headers": {"src": "{{payload.zrodlo}}"}}},
        {"zrodlo": "crm"},
    )
    assert res.outcome == "ok" and res.status == 202
    async with db.holder.sessionmaker() as s:
        [msg] = await queue_messages(s, "zlecenia")
        assert msg.properties_json["headers"]["src"] == "crm"
        assert msg.properties_json["correlation_id"] == res.body["correlation_id"]
        await publish_message(
            s, "zlecenia-odp", {"wynik": "przyjete"}, "c", properties={"correlation_id": "r1"}
        )
    target = {"routing_key": "zlecenia", "reply": {"queue": "zlecenia-odp"}}
    res = await rabbit(target, {"a": 1}, ctx={"correlation_id": "r1"})
    assert res.outcome == "ok" and res.body == {"wynik": "przyjete"}
    res = await rabbit(target, {"a": 2}, timeout=0.3, ctx={"correlation_id": "r2"})
    assert res.outcome == "timeout"


async def test_rabbit_odrzucenia_brokera(client: AsyncClient) -> None:
    await _channels(client)
    res = await rabbit({"routing_key": "nie-ma"}, {})
    assert res.outcome == "http_error" and res.status == 404
    res = await rabbit({"exchange": "brak", "routing_key": "x"}, {})
    assert res.outcome == "http_error" and res.status == 404


@pytest.fixture
async def kafka_broker(client: AsyncClient):
    server = KafkaWireServer("127.0.0.1", 0, "127.0.0.1")
    await server.start()
    yield server
    await server.stop()


async def test_kafka_zewnetrzny_przez_aiokafka(
    client: AsyncClient, kafka_broker: KafkaWireServer
) -> None:
    from modules.connectors.transports.kafka import close_producers

    await _channels(client)
    try:
        res = await kafka(
            {
                "internal": False,
                "bootstrap": kafka_broker.bootstrap,
                "topic": "zamowienia",
                "key": "k1",
            },
            {"id": 9},
            timeout=5,
        )
    finally:
        await close_producers()
    assert res.outcome == "ok", res.message
    assert res.body["topic"] == "zamowienia"
    async with db.holder.sessionmaker() as s:
        [event] = await topic_events(s, "zamowienia")
    assert event.payload_json == {"id": 9} and event.key == "k1"


@pytest.fixture
async def amqp_broker(client: AsyncClient):
    server = await start_amqp("127.0.0.1", 0, "127.0.0.1")
    assert server is not None
    yield server
    await stop_amqp()


async def test_rabbit_zewnetrzny_przez_aio_pika(client: AsyncClient, amqp_broker) -> None:
    from modules.connectors.transports.rabbit import close_connections, with_credentials

    await _channels(client)
    url = amqp_broker.url
    cred = ResolvedCredential(
        id="c", name="r", kind="basic", secret={"username": "guest", "password": "guest"}
    )
    bare = url.split("://", 1)[0] + "://" + url.split("@", 1)[-1]
    assert with_credentials(bare, cred).startswith(url.split("://", 1)[0] + "://guest:guest@")
    try:
        res = await rabbit(
            {"internal": False, "url": bare, "routing_key": "zlecenia"},
            {"z": 1},
            timeout=5,
            cred=cred,
        )
    finally:
        await close_connections()
    assert res.outcome == "ok", res.message
    async with db.holder.sessionmaker() as s:
        [msg] = await queue_messages(s, "zlecenia")
    assert msg.payload_json == {"z": 1}
