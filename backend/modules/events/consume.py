"""Konsumpcja tematu przez HTTP jak klient Kafki: grupy, offsety, lag, reset,
symulowane odrzucenia z przekazaniem do `{temat}.retry-{n}` / `{temat}.DLT` i replay z DLT."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select

from app.core.channels import should_reject
from app.core.errors import DomainError
from modules.events import service as topics
from modules.events.log import apply_retention, publish_event
from modules.events.models import ConsumerOffset, EventLog, TopicDef

DLT_HEADERS = (
    "kafka_dlt-original-topic",
    "kafka_dlt-original-partition",
    "kafka_dlt-original-offset",
    "kafka_dlt-exception-message",
    "kafka_dlt-exception-fqcn",
    "retry_topic-attempts",
)


async def _offsets(session: Any, topic: str, group: str) -> dict[int, ConsumerOffset]:
    rows = await session.scalars(
        select(ConsumerOffset).where(
            ConsumerOffset.topic_slug == topic, ConsumerOffset.group_id == group
        )
    )
    return {r.partition: r for r in rows}


def _start(topic: TopicDef, records: list[EventLog], partition: int) -> int:
    """Log start offset: najstarszy zachowany rekord albo log-end, gdy partycja pusta."""
    offs = [r.offset for r in records if r.partition == partition]
    return min(offs) if offs else int((topic.offsets_json or {}).get(str(partition), 0))


def _end(topic: TopicDef, partition: int) -> int:
    return int((topic.offsets_json or {}).get(str(partition), 0))


async def _records(session: Any, slug: str) -> list[EventLog]:
    return list(
        await session.scalars(
            select(EventLog)
            .where(EventLog.topic_slug == slug, EventLog.status == "ok")
            .order_by(EventLog.partition, EventLog.offset)
        )
    )


def _root(topic: TopicDef) -> str:
    return topic.dead_letter_of or topic.slug


async def forward_failed(
    session: Any, topic: TopicDef, record: EventLog, reason: str
) -> str | None:
    """Rekord, którego konsument nie przetworzył: następny temat retry albo DLT (None = brak)."""
    root = await topics.get_topic(session, _root(topic))
    assert root is not None
    cfg = root.config
    attempts = int((record.headers_json or {}).get("retry_topic-attempts", 0)) + 1
    if attempts <= cfg["retries"]:
        target = topics.retry_slug(root.slug, attempts)
    elif cfg["dead_letter"] or cfg["retries"]:
        target = topics.dlt_slug(root.slug)
    else:
        return None
    prev = record.headers_json or {}
    first = "kafka_dlt-original-topic" not in prev  # z retry zachowujemy pierwotne położenie
    headers = {
        **prev,
        "kafka_dlt-original-topic": prev.get("kafka_dlt-original-topic", record.topic_slug),
        "kafka_dlt-original-partition": str(record.partition)
        if first
        else prev["kafka_dlt-original-partition"],
        "kafka_dlt-original-offset": str(record.offset)
        if first
        else prev["kafka_dlt-original-offset"],
        "kafka_dlt-exception-message": reason,
        "kafka_dlt-exception-fqcn": "freerest.SimulatedConsumerFailure",
        "retry_topic-attempts": str(attempts),
    }
    dest = await topics.get_topic(session, target)
    assert dest is not None
    await publish_event(
        session,
        target,
        record.payload_json,
        source=f"dead-letter:{record.topic_slug}",
        key=record.key,
        headers=headers,
        partition=record.partition if record.partition < dest.config["partitions"] else None,
    )
    return target


def _visible(topic: TopicDef, record: EventLog, root_cfg: dict[str, Any]) -> bool:
    """Rekord w temacie retry jest widoczny dopiero po `retry_delay_ms`."""
    if not topic.dead_letter_of or topic.slug.endswith(".DLT"):
        return True
    ready = record.occurred_at.replace(tzinfo=UTC) + timedelta(
        milliseconds=root_cfg["retry_delay_ms"]
    )
    return ready <= datetime.now(UTC)


async def consume(
    session: Any,
    topic_slug: str,
    group: str,
    client: str = "",
    max_records: int = 100,
    reset: str = "earliest",
) -> dict[str, Any]:
    """Pobiera rekordy od zatwierdzonego offsetu grupy i zatwierdza (auto-commit)."""
    topic = await topics.get_topic(session, topic_slug)
    assert topic is not None
    root = await topics.get_topic(session, _root(topic))
    assert root is not None
    if root.config["state"] == "unavailable":
        raise DomainError("events.unavailable", "Temat jest niedostępny (awaria).", status=503)
    await apply_retention(session, topic)
    records = await _records(session, topic_slug)
    offsets = await _offsets(session, topic_slug, group)
    out: list[dict[str, Any]] = []
    forwarded: list[dict[str, Any]] = []
    dropped = 0
    now = datetime.now(UTC)
    for p in range(topic.config["partitions"]):
        row = offsets.get(p)
        if row is None:
            first = _start(topic, records, p) if reset == "earliest" else _end(topic, p)
            row = ConsumerOffset(
                topic_slug=topic_slug,
                group_id=group,
                partition=p,
                committed=first,
                owner_id="system",
            )
            session.add(row)
        row.committed = max(row.committed, _start(topic, records, p))
        row.client, row.last_seen = client, now
        for rec in [r for r in records if r.partition == p and r.offset >= row.committed]:
            if len(out) >= max_records or not _visible(topic, rec, root.config):
                break
            row.committed = rec.offset + 1
            message = {"payload": rec.payload_json, "headers": rec.headers_json, "key": rec.key}
            token = f"{group}:{rec.topic_slug}:{rec.partition}:{rec.offset}"
            if not topic.slug.endswith(".DLT") and should_reject(
                root.config["reject"], message, token
            ):
                target = await forward_failed(session, topic, rec, "symulowane odrzucenie")
                if target is None:
                    dropped += 1
                else:
                    forwarded.append({"offset": rec.offset, "partition": p, "to": target})
                continue
            out.append(rec.public())
    await session.commit()
    return {"records": out, "dead_lettered": forwarded, "dropped": dropped}


async def nack(
    session: Any, topic_slug: str, partition: int, offset: int, reason: str = ""
) -> dict[str, Any]:
    """Konsument jawnie zgłasza błąd przetworzenia rekordu → retry/DLT."""
    topic = await topics.get_topic(session, topic_slug)
    assert topic is not None
    rec = await session.scalar(
        select(EventLog).where(
            EventLog.topic_slug == topic_slug,
            EventLog.partition == partition,
            EventLog.offset == offset,
        )
    )
    if rec is None:
        raise DomainError("events.record_not_found", "Nie ma rekordu o tym offsecie.", status=404)
    target = await forward_failed(session, topic, rec, reason or "nack konsumenta")
    if target is None:
        raise DomainError(
            "events.no_dead_letter", "Temat nie ma DLT ani tematów retry (włącz dead_letter).", 409
        )
    return {"to": target}


_live_sources: list[Callable[[str], list[dict[str, Any]]]] = []


def add_live_groups(source: Callable[[str], list[dict[str, Any]]]) -> Callable[[], None]:
    """Źródło aktywnych grup tematu (broker Kafki: `[{group, state, members: [{client, host,
    partitions}]}]`). Zwraca funkcję wypisującą źródło."""
    _live_sources.append(source)
    return lambda: _live_sources.remove(source) if source in _live_sources else None


def _live(topic_slug: str) -> dict[str, dict[str, Any]]:
    return {g["group"]: g for src in list(_live_sources) for g in src(topic_slug)}


async def groups(session: Any, topic_slug: str) -> list[dict[str, Any]]:
    """Grupy konsumentów tematu: offset zatwierdzony, log-end i lag per partycja. Grupy podłączone
    do brokera bez zatwierdzonego offsetu też są na liście (`committed`/`lag` = None)."""
    topic = await topics.get_topic(session, topic_slug)
    assert topic is not None
    records = await _records(session, topic_slug)
    rows = await session.scalars(
        select(ConsumerOffset).where(ConsumerOffset.topic_slug == topic_slug)
    )
    by_group: dict[str, list[ConsumerOffset]] = {}
    for r in rows:
        by_group.setdefault(r.group_id, []).append(r)
    live = _live(topic_slug)
    out = []
    for group in sorted(by_group.keys() | live.keys()):
        parts = by_group.get(group, [])
        members = live.get(group, {}).get("members", [])
        stored = {r.partition: r for r in parts}
        assigned = {p for m in members for p in m["partitions"]}
        detail = []
        for p in sorted(stored.keys() | assigned):
            end = _end(topic, p)
            if p in stored:
                committed: int | None = max(stored[p].committed, _start(topic, records, p))
            else:
                committed = None
            detail.append(
                {
                    "partition": p,
                    "committed": committed,
                    "end": end,
                    "lag": None if committed is None else end - committed,
                }
            )
        clients = {p.client for p in parts if p.client} | {
            f"{m['client'] or '?'}@{m['host']}" for m in members
        }
        out.append(
            {
                "group": group,
                "state": live[group]["state"] if group in live else "",
                "members": len(members),
                "clients": sorted(clients),
                "last_seen": max(p.last_seen for p in parts).isoformat() if parts else None,
                "partitions": detail,
                "lag": sum(d["lag"] for d in detail if d["lag"] is not None),
            }
        )
    return out


_reset_listeners: list[Callable[[str], None]] = []


def on_group_reset(listener: Callable[[str], None]) -> Callable[[], None]:
    """Powiadomienie o resecie offsetów grupy (np. broker Kafki wymusza wtedy rebalans
    podłączonych konsumentów). Zwraca funkcję wypisującą słuchacza."""
    _reset_listeners.append(listener)
    return lambda: _reset_listeners.remove(listener) if listener in _reset_listeners else None


async def reset_group(
    session: Any, topic_slug: str, group: str, to: str | int, partition: int | None = None
) -> list[dict[str, Any]]:
    """Reset offsetu grupy: `earliest`, `latest` albo konkretny offset (jak kafka-consumer-groups)."""
    topic = await topics.get_topic(session, topic_slug)
    assert topic is not None
    records = await _records(session, topic_slug)
    offsets = await _offsets(session, topic_slug, group)
    for m in _live(topic_slug).get(group, {}).get("members", []):
        for p in m["partitions"]:  # grupa aktywna bez commitu: reset zakłada offsety
            if p not in offsets:
                offsets[p] = ConsumerOffset(
                    topic_slug=topic_slug, group_id=group, partition=p, owner_id="system"
                )
                session.add(offsets[p])
    if not offsets:
        raise DomainError("events.group_not_found", f"Grupa „{group}” nie istnieje.", status=404)
    for p, row in offsets.items():
        if partition is not None and p != partition:
            continue
        if to == "earliest":
            row.committed = _start(topic, records, p)
        elif to == "latest":
            row.committed = _end(topic, p)
        else:
            row.committed = max(0, min(int(to), _end(topic, p)))
    await session.commit()
    for listener in list(_reset_listeners):
        listener(group)
    return [g for g in await groups(session, topic_slug) if g["group"] == group]


async def replay(session: Any, topic_slug: str, ids: list[str] | None = None) -> dict[str, Any]:
    """Ponowne wysłanie rekordów z DLT/retry na temat źródłowy (pojedynczo albo hurtem)."""
    topic = await topics.get_topic(session, topic_slug)
    assert topic is not None
    if not topic.dead_letter_of:
        raise DomainError("events.not_dead_letter", "Replay działa na tematach DLT i retry.")
    stmt = select(EventLog).where(EventLog.topic_slug == topic_slug, EventLog.status == "ok")
    if ids:
        stmt = stmt.where(EventLog.id.in_(ids))
    count = 0
    for rec in list(await session.scalars(stmt.order_by(EventLog.partition, EventLog.offset))):
        origin = (rec.headers_json or {}).get("kafka_dlt-original-topic") or topic.dead_letter_of
        headers = {k: v for k, v in (rec.headers_json or {}).items() if k not in DLT_HEADERS}
        await publish_event(
            session,
            origin,
            rec.payload_json,
            source=f"replay:{topic_slug}",
            key=rec.key,
            headers=headers,
        )
        count += 1
    return {"replayed": count, "to": topic.dead_letter_of}
