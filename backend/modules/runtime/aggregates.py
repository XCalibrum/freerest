"""Zdarzenia agregatu: zmiana pozycji publikuje `{korzeń}.changed` na kanałach rekordu nadrzędnego."""

import logging
from typing import Any

from app.core.errors import DomainError
from modules.events import list_topics, publish_event
from modules.objects import (
    Change,
    ObjectDef,
    ObjectRecord,
    aggregate_roots,
    parse_expand,
)
from modules.queues import list_queues, publish_message
from modules.runtime.behavior import expand_items
from modules.runtime.respond import _all_masked_keys

log = logging.getLogger(__name__)


def _channels(items: list[Any], key: str, system_slug: str) -> list[Any]:
    """Kanały pary obiektu: w systemie wywołanego mocka, a gdy go tam nie ma — wszystkie."""
    own = [c for c in items if c.managed_object == key]
    return [c for c in own if c.system == system_slug] or own


async def publish_aggregates(
    session: Any,
    system_slug: str,
    changes: list[Change],
    *,
    source: str,
    published_id: str | None = None,
) -> None:
    """`published_id` to rekord, którego własne zdarzenie już poszło — nie dostaje drugiego.

    Odmowa kanału (awaria, schemat) nie psuje odpowiedzi mocka: rekord jest już zapisany."""
    roots = [r for r in await aggregate_roots(session, changes) if r[1] != published_id]
    if not roots:
        return
    topics = await list_topics(session)
    queues = await list_queues(session)
    masked = await _all_masked_keys(session)
    for obj, record_id in roots:
        payload = await _payload(session, obj, record_id)
        for topic in _channels(topics, obj.key, system_slug):
            try:
                await publish_event(session, topic.slug, payload, source=source)
            except DomainError as exc:
                log.warning("Zdarzenie %s.changed: %s", obj.key, exc.message)
        for queue in _channels(queues, obj.key, system_slug):
            try:
                await publish_message(session, queue.slug, payload, source=source, masked=masked)
            except DomainError as exc:
                log.warning("Zdarzenie %s.changed: %s", obj.key, exc.message)


async def _payload(session: Any, obj: ObjectDef, record_id: str) -> dict[str, Any]:
    rec = await session.get(ObjectRecord, record_id)
    record = {"id": rec.id, **rec.data_json}
    tree = parse_expand(obj.publish_expand or [])
    await expand_items(session, obj.key, [record], tree, strict=False)
    return {"event": f"{obj.key}.changed", "object": obj.key, "record": record}
