"""Testy strumienia na żywo: publikacje z tematów i kolejek trafiają do bufora i strumienia SSE."""

import asyncio
import json

import pytest
from httpx import AsyncClient

from modules.livelog import LiveFeed, feed
from modules.livelog.router import stream


@pytest.fixture(autouse=True)
def _clean_feed():
    feed.clear()
    yield
    feed.clear()


async def test_publikacje_tematu_i_kolejki_w_migawce(client: AsyncClient) -> None:
    await client.post("/api/topics", json={"slug": "zamowienia"})
    await client.post("/api/queues", json={"slug": "faktury"})
    await client.post(
        "/api/topics/zamowienia/publish", json={"payload": {"nr": "Z-1"}, "key": "k1"}
    )
    await client.post("/api/queues/faktury/messages", json={"payload": {"nr": "F-1"}})

    rows = (await client.get("/api/live")).json()
    assert [(r["broker"], r["channel"]) for r in rows] == [
        ("kafka", "zamowienia"),
        ("rabbit", "faktury"),
    ]
    kafka, rabbit = rows
    assert kafka["payload"] == {"nr": "Z-1"} and kafka["key"] == "k1"
    assert kafka["partition"] == 0 and kafka["offset"] == 0
    assert rabbit["payload"] == {"nr": "F-1"} and rabbit["routing_key"] == "faktury"
    assert rabbit["seq"] > kafka["seq"]

    after = (await client.get("/api/live", params={"after": kafka["seq"]})).json()
    assert [r["channel"] for r in after] == ["faktury"]

    assert (await client.delete("/api/live")).status_code == 200
    assert (await client.get("/api/live")).json() == []


async def test_wstrzymany_temat_nie_trafia_do_strumienia(client: AsyncClient) -> None:
    await client.post("/api/topics", json={"slug": "wstrzymany"})
    await client.put("/api/topics/wstrzymany/config", json={"state": "paused"})
    await client.post("/api/topics/wstrzymany/publish", json={"payload": {"a": 1}})
    assert (await client.get("/api/live")).json() == []


def test_bufor_trzyma_ostatnie_wpisy() -> None:
    small = LiveFeed(size=3)
    for i in range(5):
        small.record("kafka", "t", {"payload": i})
    assert [e["payload"] for e in small.snapshot()] == [2, 3, 4]
    assert [e["seq"] for e in small.snapshot(after=4)] == [5]
    assert [e["payload"] for e in small.snapshot(limit=1)] == [4]


async def test_strumien_sse_zalegle_i_nowe() -> None:
    source = LiveFeed()
    source.record("kafka", "a", {"payload": 1})
    source.record("kafka", "b", {"payload": 2})
    stop = False

    async def disconnected() -> bool:
        return stop

    gen = stream(source, after=1, disconnected=disconnected, keepalive=0.05)
    assert await anext(gen) == "retry: 2000\n\n"
    frame = await anext(gen)  # zaległy wpis po `after`
    assert frame.startswith("id: 2\n")
    assert json.loads(frame.split("data: ", 1)[1])["channel"] == "b"
    assert source.subscribers == 1

    nxt = asyncio.ensure_future(anext(gen))
    await asyncio.sleep(0)
    source.record("rabbit", "q", {"payload": 3})
    frame = await nxt
    assert frame.startswith("id: 3\n") and '"broker": "rabbit"' in frame

    assert await anext(gen) == ": keepalive\n\n"
    stop = True
    with pytest.raises(StopAsyncIteration):
        await anext(gen)
    assert source.subscribers == 0
