"""Akceptacja fazy 3 na blokującym kliencie pika: potwierdzenia wydawcy, mandatory → basic.return,
kolejka nazwana przez serwer (exclusive), basic.get i ack."""

import asyncio

import pytest
from httpx import AsyncClient

from modules.amqp_wire import AmqpWireServer, start_amqp, stop_amqp

pika = pytest.importorskip("pika")


@pytest.fixture
async def broker(client: AsyncClient):
    server = await start_amqp("127.0.0.1", 0, "127.0.0.1")
    assert server is not None
    yield server
    await stop_amqp()


def _scenario(url: str) -> dict:
    out: dict = {}
    conn = pika.BlockingConnection(pika.URLParameters(url))
    ch = conn.channel()
    ch.confirm_delivery()
    ch.exchange_declare("powiadomienia", exchange_type="fanout")
    q = ch.queue_declare("", exclusive=True).method.queue
    out["queue"] = q
    ch.queue_bind(q, "powiadomienia")
    ch.basic_publish("powiadomienia", "", b'{"x": 1}', pika.BasicProperties(message_id="m-1"))
    try:
        ch.basic_publish("", "brak-kolejki", b"{}", mandatory=True)
        out["unroutable"] = "przyjety"
    except pika.exceptions.UnroutableError:
        out["unroutable"] = "zwrocony"
    for _ in range(40):
        method, props, body = ch.basic_get(q)
        if method:
            out["body"], out["message_id"] = body, props.message_id
            ch.basic_ack(method.delivery_tag)
            break
        conn.sleep(0.05)
    conn.close()
    return out


async def test_pika_confirms_mandatory_i_kolejka_tymczasowa(
    client: AsyncClient, broker: AmqpWireServer
) -> None:
    out = await asyncio.to_thread(_scenario, broker.url)
    assert out["queue"].startswith("amq.gen-")
    assert out["unroutable"] == "zwrocony"
    assert out["body"] == b'{"x":1}' and out["message_id"] == "m-1"
    # exclusive: po zamknięciu połączenia kolejka znika
    for _ in range(20):
        slugs = [q["slug"] for q in (await client.get("/api/queues")).json()]
        if out["queue"] not in slugs:
            break
        await asyncio.sleep(0.05)
    assert out["queue"] not in slugs
