"""Odczyt logu przez protokół: Fetch (long polling) i ListOffsets — na `EventLog` modułu `events`."""

import asyncio
import time
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from app.core.payloads import from_payload
from modules.events import EventLog, TopicDef, get_topic
from modules.kafka_wire.common import (
    LEADER_NOT_AVAILABLE,
    NONE,
    OFFSET_OUT_OF_RANGE,
    UNKNOWN_TOPIC,
    Conn,
)
from modules.kafka_wire.records import Record, encode_batch


async def log_start(session: Any, topic: str, partition: int) -> int:
    first = await session.scalar(
        select(EventLog.offset)
        .where(
            EventLog.topic_slug == topic, EventLog.partition == partition, EventLog.status == "ok"
        )
        .order_by(EventLog.offset)
        .limit(1)
    )
    if first is not None:
        return int(first)
    t = await get_topic(session, topic, required=False)
    return _end(t, partition) if t else 0


def _end(topic: TopicDef, partition: int) -> int:
    return int((topic.offsets_json or {}).get(str(partition), 0))


def _ms(at: datetime) -> int:
    """SQLite oddaje czas bez strefy — zapisany był w UTC."""
    return int((at if at.tzinfo else at.replace(tzinfo=UTC)).timestamp() * 1000)


def _record(e: EventLog) -> Record:
    return Record(
        key=None if e.key is None else e.key.encode("utf-8"),
        value=from_payload(e.payload_json),
        headers=[(k, str(v).encode("utf-8")) for k, v in (e.headers_json or {}).items()],
        timestamp=_ms(e.occurred_at),
        offset=e.offset,
    )


async def _fetch_partition(session: Any, name: str, p: dict[str, Any]) -> dict[str, Any]:
    part = p["partition"]
    out: dict[str, Any] = {
        "partition_index": part,
        "high_watermark": -1,
        "last_stable_offset": -1,
        "log_start_offset": -1,
        "preferred_read_replica": -1,  # 0 = „czytaj z repliki 0” — klient odrzuca wtedy dane
    }
    topic = await get_topic(session, name, required=False)
    if topic is None or not 0 <= part < topic.config["partitions"]:
        return {**out, "error_code": UNKNOWN_TOPIC}
    if topic.config["state"] == "unavailable":
        return {**out, "error_code": LEADER_NOT_AVAILABLE}
    end, start = _end(topic, part), await log_start(session, name, part)
    out.update(high_watermark=end, last_stable_offset=end, log_start_offset=start)
    offset = p["fetch_offset"]
    if offset < start or offset > end:
        return {**out, "error_code": OFFSET_OUT_OF_RANGE}
    rows = await session.scalars(
        select(EventLog)
        .where(
            EventLog.topic_slug == name,
            EventLog.partition == part,
            EventLog.status == "ok",
            EventLog.offset >= offset,
        )
        .order_by(EventLog.offset)
        .limit(500)
    )
    budget, picked = max(p.get("partition_max_bytes") or 0, 1), []
    for e in rows:
        picked.append(_record(e))
        budget -= e.size + 64
        if budget <= 0:  # pierwszy rekord zawsze, nawet ponad limit — jak w Kafce
            break
    return {**out, "error_code": NONE, "records": encode_batch(picked)}


_signals: dict[asyncio.AbstractEventLoop, asyncio.Event] = {}


def _signal() -> asyncio.Event:
    loop = asyncio.get_running_loop()
    if loop not in _signals:
        _signals.clear()  # stara pętla (np. poprzedni test) już nie istnieje
        _signals[loop] = asyncio.Event()
    return _signals[loop]


def wake() -> None:
    """Budzi czekające Fetch (long polling) po zapisie przez protokół Kafki."""
    _signal().set()


async def fetch(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    deadline = time.monotonic() + max(req.get("max_wait_ms") or 0, 0) / 1000
    while True:
        session.expire_all()
        responses = []
        any_data = False
        for t in req["topics"] or []:
            parts = [await _fetch_partition(session, t["topic"], p) for p in t["partitions"] or []]
            any_data |= any(x.get("records") for x in parts)
            responses.append({"topic": t["topic"], "partitions": parts})
        left = deadline - time.monotonic()
        if any_data or left <= 0:
            return {"error_code": NONE, "session_id": 0, "responses": responses}
        signal = _signal()
        signal.clear()
        try:
            await asyncio.wait_for(signal.wait(), timeout=min(left, 0.1))
        except TimeoutError:
            pass  # zapis z HTTP/UI nie budzi zdarzenia — sprawdzamy log co 100 ms


async def list_offsets(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    topics = []
    for t in req["topics"] or []:
        topic = await get_topic(session, t["name"], required=False)
        parts = []
        for p in t["partitions"] or []:
            idx, ts = p["partition_index"], p["timestamp"]
            if topic is None or not 0 <= idx < topic.config["partitions"]:
                parts.append(
                    {
                        "partition_index": idx,
                        "error_code": UNKNOWN_TOPIC,
                        "timestamp": -1,
                        "offset": -1,
                    }
                )
                continue
            if ts == -2:
                offset = await log_start(session, t["name"], idx)
            elif ts >= 0:
                offset = await _offset_for_time(session, topic, idx, ts)
            else:  # -1 latest, -3 max timestamp: koniec logu
                offset = _end(topic, idx)
            parts.append(
                {"partition_index": idx, "error_code": NONE, "timestamp": -1, "offset": offset}
            )
        topics.append({"name": t["name"], "partitions": parts})
    return {"topics": topics}


async def _offset_for_time(session: Any, topic: TopicDef, partition: int, ts_ms: int) -> int:
    rows = await session.scalars(
        select(EventLog)
        .where(
            EventLog.topic_slug == topic.slug,
            EventLog.partition == partition,
            EventLog.status == "ok",
        )
        .order_by(EventLog.offset)
    )
    for e in rows:
        if _ms(e.occurred_at) >= ts_ms:
            return e.offset
    return _end(topic, partition)
