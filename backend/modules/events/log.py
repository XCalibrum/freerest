"""Log tematu jak w Kafce: publikacja z kluczem/nagłówkami na partycję z offsetem,
limity rozmiaru i schematu, retencja (delete/compact) oraz wstrzymanie publikacji."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select

from app.core.channels import schema_issues
from app.core.errors import DomainError, ValidationFailed
from app.core.listeners import PublishHub
from modules.events import service as topics
from modules.events.models import EventLog, TopicDef
from modules.events.partition import partition_for


def _size(payload: Any, key: str | None, headers: dict[str, Any]) -> int:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return len(raw) + len((key or "").encode()) + sum(len(f"{k}{v}") for k, v in headers.items())


def _next_offset(topic: TopicDef, partition: int) -> int:
    offsets = dict(topic.offsets_json or {})
    current = int(offsets.get(str(partition), 0))
    offsets[str(partition)] = current + 1
    topic.offsets_json = offsets  # nowy słownik — SQLAlchemy widzi zmianę JSON
    return current


async def _count(session: Any, topic_slug: str) -> int:
    rows = await session.scalars(select(EventLog.id).where(EventLog.topic_slug == topic_slug))
    return len(list(rows))


#: słuchacze publikacji na tematy (łączniki R20): (temat, rekord) po zapisaniu rekordu
publish_hub = PublishHub("events")


def add_publish_listener(listener) -> None:
    publish_hub.add(listener)


def _view(entry: EventLog) -> dict[str, Any]:
    return {
        "id": entry.id,
        "payload": entry.payload_json,
        "headers": dict(entry.headers_json or {}),
        "key": entry.key,
        "source": entry.source,
        "partition": entry.partition,
        "offset": entry.offset,
    }


async def publish_event(
    session: Any,
    topic_slug: str,
    payload: Any,
    source: str = "",
    *,
    key: str | None = None,
    headers: dict[str, Any] | None = None,
    partition: int | None = None,
) -> EventLog:
    """Zapis rekordu na partycji; błędy jak z brokera (za duży, zły schemat, brak klucza)."""
    topic = await topics.get_topic(session, topic_slug)
    assert topic is not None
    cfg = topic.config
    headers = {str(k): str(v) for k, v in (headers or {}).items()}
    if cfg["state"] == "unavailable":
        raise DomainError(
            "events.unavailable", f"Temat „{topic_slug}” jest niedostępny (awaria).", status=503
        )
    if cfg["schema"]:
        issues = schema_issues(cfg["schema"], payload)
        if issues:
            raise ValidationFailed(issues, "Payload nie pasuje do schematu tematu.")
    size = _size(payload, key, headers)
    if size > cfg["max_message_bytes"]:
        raise DomainError(
            "events.message_too_large",
            f"Rekord ma {size} B, a max.message.bytes to {cfg['max_message_bytes']}.",
            status=413,
        )
    if "compact" in cfg["cleanup_policy"] and key is None:
        raise DomainError(
            "events.key_required", "Temat kompaktowany przyjmuje tylko rekordy z kluczem."
        )
    if partition is not None and not 0 <= int(partition) < cfg["partitions"]:
        raise ValidationFailed([f"partition: temat ma {cfg['partitions']} partycji"])
    entry = EventLog(
        topic_slug=topic_slug,
        payload_json=payload,
        source=source,
        owner_id="system",
        key=key,
        headers_json=headers,
        size=size,
        status="held" if cfg["state"] == "paused" else "ok",
    )
    if entry.status == "ok":
        p = (
            int(partition)
            if partition is not None
            else partition_for(key, cfg["partitions"], await _count(session, topic_slug))
        )
        entry.partition, entry.offset = p, _next_offset(topic, p)
    session.add(entry)
    await session.commit()
    if entry.status == "ok":
        await topics.publisher.send(topic_slug, payload, key=key, headers=headers)
        await apply_retention(session, topic)
        await publish_hub.notify(topic_slug, _view(entry))
    return entry


async def release_held(session: Any, topic: TopicDef) -> int:
    """Wznowienie tematu: wstrzymane rekordy dostają partycję i offset w kolejności przyjęcia."""
    held = list(
        await session.scalars(
            select(EventLog)
            .where(EventLog.topic_slug == topic.slug, EventLog.status == "held")
            .order_by(EventLog.occurred_at)
        )
    )
    cfg = topic.config
    base = await _count(session, topic.slug)
    for i, entry in enumerate(held):
        if cfg["state"] == "unavailable":
            entry.status = "dropped"
            continue
        p = partition_for(entry.key, cfg["partitions"], base + i)
        entry.partition, entry.offset, entry.status = p, _next_offset(topic, p), "ok"
    await session.commit()
    for entry in held:
        if entry.status == "ok":
            await topics.publisher.send(
                topic.slug, entry.payload_json, key=entry.key, headers=entry.headers_json
            )
    return len(held)


async def apply_retention(session: Any, topic: TopicDef) -> None:
    """Retencja natychmiastowa (symulacja): wiek, rozmiar partycji i kompakcja po kluczu."""
    cfg = topic.config
    rows = list(
        await session.scalars(
            select(EventLog)
            .where(EventLog.topic_slug == topic.slug, EventLog.status == "ok")
            .order_by(EventLog.partition, EventLog.offset)
        )
    )
    doomed: set[str] = set()
    if "delete" in cfg["cleanup_policy"]:
        if cfg["retention_ms"] >= 0:
            limit = datetime.now(UTC) - timedelta(milliseconds=cfg["retention_ms"])
            doomed |= {r.id for r in rows if r.occurred_at.replace(tzinfo=UTC) < limit}
        if cfg["retention_bytes"] >= 0:
            for p in {r.partition for r in rows}:
                part = [r for r in rows if r.partition == p and r.id not in doomed]
                total = sum(r.size for r in part)
                for r in part:
                    if total <= cfg["retention_bytes"]:
                        break
                    doomed.add(r.id)
                    total -= r.size
    if "compact" in cfg["cleanup_policy"]:
        latest: dict[tuple[int, str | None], str] = {}
        for r in rows:
            latest[(r.partition, r.key)] = r.id
        doomed |= {r.id for r in rows if latest[(r.partition, r.key)] != r.id}
    if doomed:
        await session.execute(delete(EventLog).where(EventLog.id.in_(doomed)))
        await session.commit()


async def topic_events(
    session: Any, topic_slug: str, limit: int = 100, offset: int = 0
) -> list[EventLog]:
    rows = await session.scalars(
        select(EventLog)
        .where(EventLog.topic_slug == topic_slug)
        .order_by(EventLog.occurred_at.desc(), EventLog.offset.desc())
        .offset(max(offset, 0))
        .limit(limit)
    )
    return list(rows)


async def count_events(session: Any, topic_slug: str) -> int:
    """Liczba rekordów w logu tematu (do stronicowania w UI)."""
    stmt = select(func.count()).select_from(EventLog).where(EventLog.topic_slug == topic_slug)
    return int(await session.scalar(stmt) or 0)


async def purge(session: Any, topic_slug: str) -> int:
    """Czyści log (jak `kafka-delete-records` do końca): offsety dalej rosną od log-end."""
    await topics.get_topic(session, topic_slug)
    result = await session.execute(delete(EventLog).where(EventLog.topic_slug == topic_slug))
    await session.commit()
    return int(result.rowcount or 0)
