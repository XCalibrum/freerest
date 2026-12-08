"""Log wejść na system i zbiorczy widok „kto jest podłączony" (W1).

AccessLog zapisuje każde żądanie do mocka REST/SOAP; list_activity łączy je
z logami kanałów (EventLog, QueueMessage) przypisanych do tego samego systemu.
"""

from typing import Any

from sqlalchemy import select

from modules.events import ConsumerOffset, EventLog, TopicDef
from modules.queues import QueueConsumer, QueueDef, QueueMessage
from modules.runtime.models import AccessLog


async def record_access(
    session: Any, *, system: str, kind: str, client: str, target: str, status: int
) -> None:
    session.add(
        AccessLog(
            system=system,
            kind=kind,
            client=client,
            target=target,
            status=status,
            owner_id="system",
        )
    )
    await session.commit()


async def list_activity(
    session: Any, system_slug: str, limit: int = 50, offset: int = 0
) -> list[dict[str, Any]]:
    """Wszystkie interakcje z systemem od najnowszej: REST/SOAP i kanały.

    `limit`/`offset` działają na każdym źródle (log REST/SOAP, tematy, kolejki)
    osobno, a po zlaniu i posortowaniu zwracane są `limit` najnowszych —
    strona `offset/limit` jest dla danego źródła jego kolejnym oknem."""
    items: list[dict[str, Any]] = []
    for a in await session.scalars(
        select(AccessLog)
        .where(AccessLog.system == system_slug)
        .order_by(AccessLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    ):
        items.append(
            {
                "at": a.created_at.isoformat(),
                "kind": a.kind,
                "client": a.client,
                "target": a.target,
                "status": a.status,
            }
        )
    tsel = select(TopicDef.slug).where(TopicDef.system == system_slug)
    for e in await session.scalars(
        select(EventLog)
        .where(EventLog.topic_slug.in_(tsel))
        .order_by(EventLog.occurred_at.desc())
        .limit(limit)
        .offset(offset)
    ):
        items.append(
            {
                "at": e.occurred_at.isoformat(),
                "kind": "kafka",
                "client": e.source,
                "target": e.topic_slug,
                "status": None,
            }
        )
    qsel = select(QueueDef.slug).where(QueueDef.system == system_slug)
    for m in await session.scalars(
        select(QueueMessage)
        .where(QueueMessage.queue_slug.in_(qsel))
        .order_by(QueueMessage.delivered_at.desc())
        .limit(limit)
        .offset(offset)
    ):
        items.append(
            {
                "at": m.delivered_at.isoformat(),
                "kind": "rabbit",
                "client": m.source,
                "target": m.queue_slug,
                "status": None,
            }
        )
    items.extend(await _consumers(session, tsel, qsel))
    items.sort(key=lambda item: item["at"], reverse=True)
    return items[:limit]


async def _consumers(session: Any, tsel: Any, qsel: Any) -> list[dict[str, Any]]:
    """Podłączeni konsumenci: grupy Kafki (ostatni poll) i konsumenci kolejek Rabbit."""
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for o in await session.scalars(
        select(ConsumerOffset)
        .where(ConsumerOffset.topic_slug.in_(tsel))
        .order_by(ConsumerOffset.last_seen.desc())
    ):
        if (o.topic_slug, o.group_id) in seen:
            continue
        seen.add((o.topic_slug, o.group_id))
        out.append(
            {
                "at": o.last_seen.isoformat(),
                "kind": "kafka-consumer",
                "client": f"{o.group_id} ({o.client})" if o.client else o.group_id,
                "target": o.topic_slug,
                "status": None,
            }
        )
    for c in await session.scalars(select(QueueConsumer).where(QueueConsumer.queue_slug.in_(qsel))):
        out.append(
            {
                "at": c.last_seen.isoformat(),
                "kind": "rabbit-consumer",
                "client": f"{c.tag} ({c.client})" if c.client else c.tag,
                "target": c.queue_slug,
                "status": None,
            }
        )
    return out
