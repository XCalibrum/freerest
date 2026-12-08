"""Stany awarii tematu widziane przez protokół: niedostępny lider, wstrzymanie, nieznany temat."""

import struct

import pytest
from httpx import AsyncClient

from modules.kafka_wire.codec import Reader, read_struct, write_struct
from modules.kafka_wire.handlers import Conn
from modules.kafka_wire.records import Record, encode_batch
from modules.kafka_wire.schemas import FETCH, METADATA, PRODUCE
from modules.kafka_wire.server import respond


def _frame(api_key: int, version: int, body: bytes) -> bytes:
    return struct.pack(">hhih", api_key, version, 7, 4) + b"test" + body


async def _call(api, version: int, req: dict) -> dict:
    out = await respond(
        _frame(api.key, version, write_struct(api.request, req, version, False)),
        Conn("", "t", "h", 1),
    )
    assert out is not None
    r = Reader(out)
    assert r.fmt(">i") == 7
    return read_struct(r, api.response, version, False)


@pytest.fixture
async def topic(client: AsyncClient) -> str:
    await client.post("/api/systems", json={"name": "s"})
    await client.post("/api/topics", json={"slug": "awaria", "system": "s"})
    return "awaria"


async def test_niedostepny_temat_nie_ma_lidera(client: AsyncClient, topic: str) -> None:
    await client.put(f"/api/topics/{topic}/config", json={"state": "unavailable"})
    meta = await _call(METADATA, 1, {"topics": [{"name": topic}, {"name": "brak"}]})
    part = meta["topics"][0]["partitions"][0]
    assert (part["error_code"], part["leader_id"]) == (5, -1)
    assert meta["topics"][1]["error_code"] == 3


async def test_wstrzymany_temat_przyjmuje_ale_nie_wydaje(client: AsyncClient, topic: str) -> None:
    await client.put(f"/api/topics/{topic}/config", json={"state": "paused"})
    batch = encode_batch([Record(b"k", b'{"x":1}', [], 0, 0)])
    req = {
        "acks": 1,
        "timeout_ms": 1000,
        "topic_data": [{"name": topic, "partition_data": [{"index": 0, "records": batch}]}],
    }
    resp = await _call(PRODUCE, 7, req)
    part = resp["responses"][0]["partition_responses"][0]
    assert (part["error_code"], part["base_offset"]) == (0, -1)
    events = (await client.get(f"/api/topics/{topic}/events")).json()
    assert events[0]["status"] == "held"
    fetch = {
        "max_wait_ms": 0,
        "min_bytes": 1,
        "max_bytes": 1 << 20,
        "topics": [
            {
                "topic": topic,
                "partitions": [{"partition": 0, "fetch_offset": 0, "partition_max_bytes": 1 << 20}],
            }
        ],
    }
    got = (await _call(FETCH, 11, fetch))["responses"][0]["partitions"][0]
    assert got["error_code"] == 0 and not got["records"]


async def test_za_duzy_rekord_i_zla_partycja(client: AsyncClient, topic: str) -> None:
    await client.put(f"/api/topics/{topic}/config", json={"max_message_bytes": 1024})
    big = encode_batch([Record(None, b'"' + b"x" * 2000 + b'"', [], 0, 0)])
    req = {
        "acks": 1,
        "timeout_ms": 1000,
        "topic_data": [
            {
                "name": topic,
                "partition_data": [{"index": 0, "records": big}, {"index": 9, "records": big}],
            }
        ],
    }
    parts = (await _call(PRODUCE, 8, req))["responses"][0]["partition_responses"]
    assert parts[0]["error_code"] == 10 and "max.message.bytes" in parts[0]["error_message"]
    assert parts[1]["error_code"] == 3
