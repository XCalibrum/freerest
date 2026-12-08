"""Logika tematów: tworzenie, konfiguracja jak w Kafce (z tematami DLT/retry), usuwanie."""

import logging
from typing import Any

from sqlalchemy import delete, select, update

from app.core.errors import DomainError
from app.core.text import channel_name, slugify
from modules.events import config as cfgmod
from modules.events.models import ConsumerOffset, EventLog, TopicDef
from modules.events.ports import MemoryEventPublisher

log = logging.getLogger(__name__)

# Instalacja ustawiana w app/wiring.py (MemoryEventPublisher albo Kafka).
publisher: Any = MemoryEventPublisher()


def set_publisher(new: Any) -> None:
    """Podmiana publishera po starcie aplikacji (realny broker albo atrapa w testach)."""
    global publisher
    publisher = new


def dlt_slug(topic: str) -> str:
    return f"{topic}.DLT"


def retry_slug(topic: str, attempt: int) -> str:
    return f"{topic}.retry-{attempt}"


async def declare(topic: TopicDef) -> None:
    """Deklaracja na prawdziwym brokerze (best effort — mock działa także bez Kafki)."""
    try:
        await publisher.declare(topic.slug, topic.config)
    except Exception as exc:  # broker niedostępny nie blokuje zapisu definicji
        log.warning("Tematy: nie udało się zadeklarować tematu %s: %s", topic.slug, exc)


async def create_topic(
    session: Any,
    owner_id: str,
    slug: str,
    name: str = "",
    system: str = "",
    managed_object: str = "",
    config: dict[str, Any] | None = None,
    *,
    dead_letter_of: str = "",
) -> TopicDef:
    key = slug if dead_letter_of else channel_name(slug)
    if not key:
        raise DomainError("events.slug_invalid", "Temat musi mieć poprawną nazwę.")
    existing = await session.scalar(select(TopicDef).where(TopicDef.slug == key))
    if existing is not None:
        raise DomainError("events.slug_taken", f"Temat „{key}” już istnieje.")
    topic = TopicDef(
        slug=key,
        name=name,
        system=slugify(system),
        managed_object=slugify(managed_object),
        owner_id=owner_id,
        config_json=cfgmod.merge({}, config or {}),
        dead_letter_of=dead_letter_of,
        offsets_json={},
    )
    session.add(topic)
    await session.commit()
    await _sync_dead_letter_topics(session, topic)
    await declare(topic)
    return topic


async def _sync_dead_letter_topics(session: Any, topic: TopicDef) -> None:
    """`dead_letter` i `retries` tworzą/usuwają `{temat}.DLT` i `{temat}.retry-{n}`."""
    if topic.dead_letter_of:
        return
    cfg = topic.config
    wanted = [retry_slug(topic.slug, i) for i in range(1, cfg["retries"] + 1)]
    if cfg["dead_letter"] or cfg["retries"]:
        wanted.append(dlt_slug(topic.slug))
    children = await session.scalars(select(TopicDef).where(TopicDef.dead_letter_of == topic.slug))
    for child in children:
        if child.slug not in wanted:
            await _drop(session, child)
    for slug in wanted:
        if await get_topic(session, slug, required=False) is None:
            await create_topic(
                session,
                topic.owner_id,
                slug,
                name=slug,
                system=topic.system,
                config={"partitions": cfg["partitions"], "retention_ms": cfg["retention_ms"]},
                dead_letter_of=topic.slug,
            )
    await session.commit()


async def get_topic(session: Any, topic_slug: str, required: bool = True) -> TopicDef | None:
    topic = await session.scalar(select(TopicDef).where(TopicDef.slug == topic_slug))
    if topic is None and required:
        raise DomainError("events.not_found", f"Temat „{topic_slug}” nie istnieje.", status=404)
    return topic


async def list_topics(session: Any, system: str = "") -> list[TopicDef]:
    """Tematy zdarzeń, opcjonalnie tylko tego systemu, który je udostępnia."""
    stmt = select(TopicDef).order_by(TopicDef.slug)
    if system:
        stmt = stmt.where(TopicDef.system == system)
    return list(await session.scalars(stmt))


def _readonly(topic: TopicDef) -> DomainError:
    return DomainError(
        "events.readonly", "Temat wygenerowany dla obiektu jest tylko do podglądu.", status=403
    )


async def update_topic(
    session: Any, topic_slug: str, patch: dict[str, Any], *, force: bool = False
) -> TopicDef:
    topic = await get_topic(session, topic_slug)
    assert topic is not None
    if topic.managed_object and not force:
        raise _readonly(topic)
    if "name" in patch:
        topic.name = str(patch["name"])
    if "system" in patch:
        topic.system = slugify(str(patch["system"]))
    await session.commit()
    if isinstance(patch.get("config"), dict):
        await configure_topic(session, topic.slug, patch["config"])
    return topic


async def configure_topic(session: Any, topic_slug: str, patch: dict[str, Any]) -> TopicDef:
    """Zmiana parametrów brokera — także na tematach wygenerowanych (konfiguracja to nie definicja)."""
    from modules.events.log import release_held

    topic = await get_topic(session, topic_slug)
    assert topic is not None
    was_paused = topic.config["state"] == "paused"
    topic.config_json = cfgmod.merge(topic.config_json or {}, patch)
    await session.commit()
    await _sync_dead_letter_topics(session, topic)
    if was_paused and topic.config["state"] != "paused":
        await release_held(session, topic)
    await declare(topic)
    return topic


async def _drop(session: Any, topic: TopicDef) -> None:
    await session.execute(delete(EventLog).where(EventLog.topic_slug == topic.slug))
    await session.execute(delete(ConsumerOffset).where(ConsumerOffset.topic_slug == topic.slug))
    await session.delete(topic)


async def delete_topic(session: Any, topic_slug: str, *, force: bool = False) -> None:
    topic = await get_topic(session, topic_slug, required=False)
    if topic is None:
        return
    if topic.managed_object and not force:
        raise _readonly(topic)
    for child in await session.scalars(
        select(TopicDef).where(TopicDef.dead_letter_of == topic.slug)
    ):
        await _drop(session, child)
    await _drop(session, topic)
    await session.commit()


async def delete_system_topics(session: Any, system_slug: str) -> None:
    """Usuwa z brokera tematy systemu (system usunięty) razem z logiem, offsetami i DLT/retry.

    Temat bez systemu zostawałby na brokerze i konsumenci dalej widzieliby go jako istniejący."""
    topics = list(await session.scalars(select(TopicDef).where(TopicDef.system == system_slug)))
    for topic in topics:
        await delete_topic(session, topic.slug, force=True)


async def rename_topic_system(session: Any, old_slug: str, new_slug: str) -> None:
    """System zmienia nazwę API: wygenerowane tematy idą za nią nową nazwą.

    Slug wygenerowanego tematu (`{obiekt}-{system}-topic`) zmienia się wraz z nazwą API
    systemu, tak samo dzieci `{temat}.DLT` / `{temat}.retry-{n}`, wskazania `dead_letter_of`,
    log i offsety grup konsumentów. Tematy własne systemu tylko zmieniają wskazanie systemu."""
    suffix_old = f"-{old_slug}-topic"
    roots = [
        t
        for t in await session.scalars(select(TopicDef).where(TopicDef.system == old_slug))
        if t.slug.endswith(suffix_old) and not t.dead_letter_of
    ]
    wanted: dict[str, str] = {}
    for topic in roots:
        new = f"{topic.slug[: -len(suffix_old)]}-{new_slug}-topic"
        if new != topic.slug and await get_topic(session, new, required=False) is None:
            wanted[topic.slug] = new
    if wanted:
        for child in await session.scalars(
            select(TopicDef).where(TopicDef.dead_letter_of.in_(list(wanted.keys())))
        ):
            new_root = wanted[child.dead_letter_of]
            new_child = f"{new_root}{child.slug[len(child.dead_letter_of) :]}"
            if (
                new_child != child.slug
                and await get_topic(session, new_child, required=False) is None
            ):
                wanted[child.slug] = new_child
    for old, new in wanted.items():
        await session.execute(
            update(EventLog).where(EventLog.topic_slug == old).values(topic_slug=new)
        )
        await session.execute(
            update(ConsumerOffset).where(ConsumerOffset.topic_slug == old).values(topic_slug=new)
        )
        await session.execute(
            update(TopicDef).where(TopicDef.dead_letter_of == old).values(dead_letter_of=new)
        )
        await session.execute(update(TopicDef).where(TopicDef.slug == old).values(slug=new))
        renamed = await get_topic(session, new)
        if renamed is not None:
            await declare(renamed)
    await session.execute(
        update(TopicDef).where(TopicDef.system == old_slug).values(system=new_slug)
    )
    await session.commit()
