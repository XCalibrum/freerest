"""Obsługa API Kafki na stanie symulacji `events`: te same tematy, partycje, offsety i stany awarii,
które widać w UI i w HTTP API. Jeden broker (node 0) jest liderem wszystkich partycji.
Zapis i metadane tutaj, odczyt w `reading.py`."""

import uuid
from typing import Any

from app.core import db as dbmod
from app.core.errors import DomainError
from app.core.payloads import text, to_payload
from modules.events import TopicDef, get_topic, list_topics, publish_event
from modules.kafka_wire.common import (
    CORRUPT_MESSAGE,
    INVALID_RECORD,
    LEADER_NOT_AVAILABLE,
    MESSAGE_TOO_LARGE,
    NONE,
    UNKNOWN_OPS,
    UNKNOWN_SERVER_ERROR,
    UNKNOWN_TOPIC,
    UNSUPPORTED_COMPRESSION,
    Conn,
    producer_ids,
)
from modules.kafka_wire.groups import GROUP_HANDLERS
from modules.kafka_wire.reading import fetch, list_offsets, log_start, wake
from modules.kafka_wire.records import CorruptBatch, UnsupportedCompression, decode_batches

__all__ = ["Conn", "handle"]


def _topic_id(topic: TopicDef) -> uuid.UUID:
    try:
        return uuid.UUID(hex=topic.id)
    except ValueError:
        return uuid.uuid5(uuid.NAMESPACE_URL, topic.slug)


async def metadata(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    wanted = req.get("topics")
    if wanted is None:
        topics: list[tuple[str, TopicDef | None]] = [
            (t.slug, t) for t in await list_topics(session)
        ]
    else:
        topics = [
            (t["name"], await get_topic(session, t["name"], required=False))
            for t in wanted
            if t.get("name")
        ]
    out = []
    for name, topic in topics:
        if topic is None:
            out.append({"error_code": UNKNOWN_TOPIC, "name": name, "partitions": []})
            continue
        cfg = topic.config
        down = cfg["state"] == "unavailable"
        out.append(
            {
                "name": name,
                "topic_id": _topic_id(topic),
                "topic_authorized_operations": UNKNOWN_OPS,
                "partitions": [
                    {
                        "error_code": LEADER_NOT_AVAILABLE if down else NONE,
                        "partition_index": p,
                        "leader_id": -1 if down else 0,
                        "replica_nodes": [0],
                        "isr_nodes": [] if down else [0],
                    }
                    for p in range(cfg["partitions"])
                ],
            }
        )
    return {
        "brokers": [{"node_id": 0, "host": conn.host, "port": conn.port}],
        "cluster_id": "freerest",
        "controller_id": 0,
        "topics": out,
        "cluster_authorized_operations": UNKNOWN_OPS,
    }


def _error_for(exc: DomainError) -> int:
    return {
        "events.unavailable": LEADER_NOT_AVAILABLE,
        "events.message_too_large": MESSAGE_TOO_LARGE,
        "events.not_found": UNKNOWN_TOPIC,
    }.get(exc.code, INVALID_RECORD if exc.status < 500 else UNKNOWN_SERVER_ERROR)


async def _produce_partition(
    session: Any, topic: str, partition: int, data: bytes | None, conn: Conn
) -> dict[str, Any]:
    result: dict[str, Any] = {"index": partition, "base_offset": -1, "log_append_time_ms": -1}
    known = await get_topic(session, topic, required=False)
    if known is None or not 0 <= partition < known.config["partitions"]:
        return {
            **result,
            "error_code": UNKNOWN_TOPIC,
            "error_message": f"brak tematu/partycji {topic}[{partition}]",
        }
    try:
        records = decode_batches(data or b"")
    except UnsupportedCompression as exc:
        return {**result, "error_code": UNSUPPORTED_COMPRESSION, "error_message": str(exc)}
    except (CorruptBatch, ValueError) as exc:
        return {**result, "error_code": CORRUPT_MESSAGE, "error_message": str(exc)}
    try:
        for i, rec in enumerate(records):
            entry = await publish_event(
                session,
                topic,
                to_payload(rec.value),
                source=conn.source,
                key=text(rec.key),
                headers={k: text(v) or "" for k, v in rec.headers},
                partition=partition,
            )
            if i == 0:
                result["base_offset"] = entry.offset if entry.status == "ok" else -1
    except DomainError as exc:
        await session.rollback()
        return {
            **result,
            "error_code": _error_for(exc),
            "error_message": "; ".join([exc.message, *exc.issues]),
        }
    return {
        **result,
        "error_code": NONE,
        "log_start_offset": await log_start(session, topic, partition),
    }


async def produce(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    responses = []
    for t in req["topic_data"] or []:
        parts = [
            await _produce_partition(session, t["name"], p["index"], p["records"], conn)
            for p in t["partition_data"] or []
        ]
        responses.append({"name": t["name"], "partition_responses": parts})
    wake()
    return {"responses": responses}


async def init_producer_id(session: Any, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    return {"error_code": NONE, "producer_id": next(producer_ids), "producer_epoch": 0}


HANDLERS = {
    0: produce,
    1: fetch,
    2: list_offsets,
    3: metadata,
    22: init_producer_id,
    **GROUP_HANDLERS,
}


async def handle(api_key: int, req: dict[str, Any], conn: Conn) -> dict[str, Any]:
    async with dbmod.holder.sessionmaker() as session:
        return await HANDLERS[api_key](session, req, conn)
