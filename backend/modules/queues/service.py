"""Definicje Rabbit: kolejki (z argumentami), exchange, bindingi i przycisk „utwórz DLQ”."""

import logging
from typing import Any

from sqlalchemy import delete, or_, select, update

from app.core.errors import DomainError
from app.core.text import channel_name, slugify
from modules.queues import config as cfgmod
from modules.queues.models import BindingDef, ExchangeDef, QueueConsumer, QueueDef, QueueMessage
from modules.queues.ports import MemoryQueuePublisher

log = logging.getLogger(__name__)

# Instalacja ustawiana w app/wiring.py (MemoryQueuePublisher albo RabbitMQ).
publisher: Any = MemoryQueuePublisher()


def set_publisher(new: Any) -> None:
    """Podmiana publishera po starcie aplikacji (realny broker albo atrapa w testach)."""
    global publisher
    publisher = new


async def _declare(kind: str, data: dict[str, Any]) -> None:
    """Deklaracja na prawdziwym brokerze (best effort — mock działa także bez Rabbita)."""
    try:
        await getattr(publisher, f"declare_{kind}")(data)
    except Exception as exc:
        log.warning("Kolejki: deklaracja %s %s nieudana: %s", kind, data.get("name"), exc)


def _readonly() -> DomainError:
    return DomainError(
        "queues.readonly", "Kolejka wygenerowana dla obiektu jest tylko do podglądu.", status=403
    )


async def create_queue(
    session: Any, owner_id: str, body: dict[str, Any], *, raw_slug: bool = False
) -> QueueDef:
    raw = str(body.get("slug") or body.get("name") or "")
    key = raw if raw_slug else channel_name(raw)
    if not key:
        raise DomainError("queues.slug_invalid", "Kolejka musi mieć poprawną nazwę.")
    if await get_queue_by_slug(session, key, required=False) is not None:
        raise DomainError("queues.slug_taken", f"Kolejka „{key}” już istnieje.")
    decl = cfgmod.check_queue(body)
    queue = QueueDef(
        slug=key,
        name=str(body.get("name", key)),
        description=str(body.get("description", "")),
        exchange=str(body.get("exchange", "")),
        routing_key=str(body.get("routing_key", "")),
        durable=decl["durable"],
        queue_type=decl["queue_type"],
        exclusive=decl["exclusive"],
        auto_delete=decl["auto_delete"],
        arguments_json=decl["arguments"],
        config_json=cfgmod.check_config({}, body.get("config") or {}),
        system=slugify(str(body.get("system", ""))),
        managed_object=slugify(str(body.get("managed_object", ""))),
        dead_letter_of=str(body.get("dead_letter_of", "")),
        owner_id=owner_id,
    )
    session.add(queue)
    await session.commit()
    await _declare("queue", queue.public())
    if queue.exchange:
        await ensure_exchange(session, owner_id, {"name": queue.exchange}, system=queue.system)
        await create_binding(
            session, owner_id, queue.exchange, queue.slug, queue.routing_key or key
        )
    return queue


async def get_queue(session: Any, ref: str, required: bool = True) -> QueueDef | None:
    """Kolejka po identyfikatorze albo po kluczu — UI i paczki linkują slugiem."""
    queue = await session.get(QueueDef, ref)
    if queue is None:
        queue = await session.scalar(select(QueueDef).where(QueueDef.slug == ref))
    if queue is None and required:
        raise DomainError("queues.not_found", f"Kolejka „{ref}” nie istnieje.", status=404)
    return queue


async def get_queue_by_slug(session: Any, slug: str, required: bool = True) -> QueueDef | None:
    queue = await session.scalar(select(QueueDef).where(QueueDef.slug == slug))
    if queue is None and required:
        raise DomainError("queues.not_found", f"Kolejka „{slug}” nie istnieje.", status=404)
    return queue


async def list_queues(session: Any, system: str = "") -> list[QueueDef]:
    """Kolejki, opcjonalnie tylko tego systemu, który je udostępnia."""
    stmt = select(QueueDef).order_by(QueueDef.slug)
    if system:
        stmt = stmt.where(QueueDef.system == system)
    return list(await session.scalars(stmt))


async def update_queue(
    session: Any, queue_id: str, patch: dict[str, Any], *, force: bool = False
) -> QueueDef:
    queue = await get_queue(session, queue_id)
    assert queue is not None
    if queue.managed_object and not force:
        raise _readonly()
    for field in ("name", "description", "exchange", "routing_key"):
        if field in patch:
            setattr(queue, field, str(patch[field]))
    if "system" in patch:
        queue.system = slugify(str(patch["system"]))
    await session.commit()
    broker = {
        k: patch[k] for k in ("durable", "exclusive", "auto_delete", "arguments") if k in patch
    }
    if broker:
        await configure_queue(session, queue.slug, broker)
    return queue


async def configure_queue(session: Any, ref: str, patch: dict[str, Any]) -> QueueDef:
    """Ustawienia brokera i symulacji — także na kolejkach wygenerowanych dla obiektu."""
    queue = await get_queue(session, ref)
    assert queue is not None
    if "queue_type" in patch and patch["queue_type"] != queue.queue_type:
        raise DomainError(
            "queues.type_locked", "Typu kolejki nie zmienia się po deklaracji (usuń i utwórz).", 409
        )
    current = {
        "queue_type": queue.queue_type,
        "durable": queue.durable,
        "exclusive": queue.exclusive,
        "auto_delete": queue.auto_delete,
        "arguments": queue.arguments,
    }
    decl = cfgmod.check_queue({**current, **patch})
    queue.durable, queue.exclusive = decl["durable"], decl["exclusive"]
    queue.auto_delete, queue.arguments_json = decl["auto_delete"], decl["arguments"]
    was_paused = queue.config["state"] == "paused"
    queue.config_json = cfgmod.check_config(queue.config_json or {}, patch)
    await session.commit()
    if was_paused and queue.config["state"] != "paused":
        from modules.queues.broker import release_held

        await release_held(session, queue)
    await _declare("queue", queue.public())
    return queue


async def delete_system_queues(session: Any, system_slug: str) -> None:
    """Usuwa z brokera kolejki i exchange systemu (system usunięty) razem z wiadomościami,
    bindingami i konsumentami. Kolejka bez systemu zostawałaby na brokerze jako istniejąca."""
    queues = list(await session.scalars(select(QueueDef).where(QueueDef.system == system_slug)))
    for queue in queues:
        await delete_queue(session, queue.id, force=True)
    exchanges = list(
        await session.scalars(select(ExchangeDef).where(ExchangeDef.system == system_slug))
    )
    for ex in exchanges:
        await delete_exchange(session, ex.name)


async def rename_queue_system(session: Any, old_slug: str, new_slug: str) -> None:
    """System zmienia nazwę API: wygenerowane kolejki idą za nią nową nazwą.

    Slug wygenerowanej kolejki (`{obiekt}-{system}-queue`) i exchange
    (`{obiekt}-{system}-exchange`) zmienia się wraz z nazwą API systemu, tak samo DLQ `{q}.dlq`,
    DLX `{q}.dlx`, bindingi, komunikaty, konsumenci i argumenty `x-dead-letter-*`.
    Kolejki własne systemu tylko zmieniają wskazanie systemu."""
    q_suffix_old = f"-{old_slug}-queue"
    roots = [
        q
        for q in await session.scalars(select(QueueDef).where(QueueDef.system == old_slug))
        if q.slug.endswith(q_suffix_old) and not q.dead_letter_of
    ]
    renames: dict[str, str] = {}
    for queue in roots:
        new = f"{queue.slug[: -len(q_suffix_old)]}-{new_slug}-queue"
        if new != queue.slug and await get_queue_by_slug(session, new, required=False) is None:
            renames[queue.slug] = new
    if renames:
        for child in await session.scalars(
            select(QueueDef).where(QueueDef.dead_letter_of.in_(list(renames.keys())))
        ):
            new_root = renames[child.dead_letter_of]
            new_child = f"{new_root}{child.slug[len(child.dead_letter_of) :]}"
            if (
                new_child != child.slug
                and await get_queue_by_slug(session, new_child, required=False) is None
            ):
                renames[child.slug] = new_child
    ex_renames: dict[str, str] = {}
    for queue in roots:
        if queue.slug not in renames or not queue.exchange:
            continue
        if queue.exchange.endswith(f"-{old_slug}-exchange"):
            candidate = queue.exchange.replace(f"-{old_slug}-exchange", f"-{new_slug}-exchange", 1)
            if (
                candidate != queue.exchange
                and await get_exchange(session, candidate, required=False) is None
            ):
                ex_renames[queue.exchange] = candidate
        dlx_old, dlx_new = f"{queue.slug}.dlx", f"{renames[queue.slug]}.dlx"
        if (
            await get_exchange(session, dlx_old, required=False) is not None
            and await get_exchange(session, dlx_new, required=False) is None
        ):
            ex_renames[dlx_old] = dlx_new
    for old, new in renames.items():
        await session.execute(
            update(QueueMessage).where(QueueMessage.queue_slug == old).values(queue_slug=new)
        )
        await session.execute(
            update(QueueConsumer).where(QueueConsumer.queue_slug == old).values(queue_slug=new)
        )
        await session.execute(update(BindingDef).where(BindingDef.queue == old).values(queue=new))
        await session.execute(
            update(BindingDef).where(BindingDef.routing_key == old).values(routing_key=new)
        )
        for owner in await session.scalars(select(QueueDef).where(QueueDef.slug == old)):
            args = owner.arguments
            changed = False
            if args.get("x-dead-letter-routing-key") == old:
                args["x-dead-letter-routing-key"] = new
                changed = True
            if args.get("x-dead-letter-exchange") == f"{old}.dlx":
                args["x-dead-letter-exchange"] = f"{new}.dlx"
                changed = True
            if changed:
                owner.arguments_json = args
        await session.execute(
            update(QueueDef).where(QueueDef.dead_letter_of == old).values(dead_letter_of=new)
        )
        await session.execute(update(QueueDef).where(QueueDef.slug == old).values(slug=new))
    for old, new in ex_renames.items():
        await session.execute(
            update(BindingDef).where(BindingDef.exchange == old).values(exchange=new)
        )
        await session.execute(update(ExchangeDef).where(ExchangeDef.name == old).values(name=new))
    if ex_renames:
        for queue in await session.scalars(select(QueueDef)):
            if ex_renames.get(queue.exchange):
                queue.exchange = ex_renames[queue.exchange]
    await session.execute(
        update(QueueDef).where(QueueDef.system == old_slug).values(system=new_slug)
    )
    await session.execute(
        update(ExchangeDef).where(ExchangeDef.system == old_slug).values(system=new_slug)
    )
    await session.commit()


async def delete_queue(session: Any, queue_id: str, *, force: bool = False) -> None:
    queue = await get_queue(session, queue_id)
    assert queue is not None
    if queue.managed_object and not force:
        raise _readonly()
    await session.execute(delete(QueueMessage).where(QueueMessage.queue_slug == queue.slug))
    await session.execute(delete(BindingDef).where(BindingDef.queue == queue.slug))
    await session.execute(delete(QueueConsumer).where(QueueConsumer.queue_slug == queue.slug))
    await session.delete(queue)
    await session.commit()


# --- exchange i bindingi -------------------------------------------------------------------


async def get_exchange(session: Any, name: str, required: bool = True) -> ExchangeDef | None:
    ex = await session.scalar(select(ExchangeDef).where(ExchangeDef.name == name))
    if ex is None and required:
        raise DomainError("queues.exchange_not_found", f"Exchange „{name}” nie istnieje.", 404)
    return ex


async def ensure_exchange(
    session: Any, owner_id: str, body: dict[str, Any], *, system: str = "", managed: str = ""
) -> ExchangeDef:
    """Deklaracja jak `exchange.declare`: istniejący z innym typem to PRECONDITION_FAILED (409)."""
    data = cfgmod.check_exchange(body)
    ex = await get_exchange(session, data["name"], required=False)
    if ex is not None:
        if "type" in body and ex.type != data["type"]:
            raise DomainError(
                "queues.exchange_type_locked",
                f"Exchange „{ex.name}” ma typ {ex.type} (PRECONDITION_FAILED).",
                status=409,
            )
        return ex
    ex = ExchangeDef(
        **data, system=slugify(system or str(body.get("system", ""))), managed_object=managed
    )
    ex.owner_id = owner_id
    session.add(ex)
    await session.commit()
    await _declare("exchange", ex.public())
    return ex


async def list_exchanges(session: Any, system: str = "") -> list[ExchangeDef]:
    stmt = select(ExchangeDef).order_by(ExchangeDef.name)
    if system:
        stmt = stmt.where(ExchangeDef.system == system)
    return list(await session.scalars(stmt))


async def delete_exchange(session: Any, name: str) -> None:
    ex = await get_exchange(session, name)
    await session.execute(delete(BindingDef).where(BindingDef.exchange == name))
    await session.delete(ex)
    await session.commit()


async def create_binding(
    session: Any,
    owner_id: str,
    exchange: str,
    queue: str,
    routing_key: str = "",
    arguments: dict[str, Any] | None = None,
) -> BindingDef:
    await get_exchange(session, exchange)
    await get_queue_by_slug(session, queue)
    existing = await session.scalar(
        select(BindingDef).where(
            BindingDef.exchange == exchange,
            BindingDef.queue == queue,
            BindingDef.routing_key == routing_key,
        )
    )
    if existing is not None:
        existing.arguments_json = dict(arguments or {})
        await session.commit()
        return existing
    binding = BindingDef(
        exchange=exchange,
        queue=queue,
        routing_key=routing_key,
        arguments_json=dict(arguments or {}),
        owner_id=owner_id,
    )
    session.add(binding)
    await session.commit()
    await _declare("binding", binding.public())
    return binding


async def list_bindings(session: Any, queue: str = "", exchange: str = "") -> list[BindingDef]:
    stmt = select(BindingDef).order_by(BindingDef.exchange, BindingDef.routing_key)
    if queue or exchange:
        stmt = stmt.where(or_(BindingDef.queue == queue, BindingDef.exchange == exchange))
    return list(await session.scalars(stmt))


async def delete_binding(session: Any, binding_id: str) -> None:
    binding = await session.get(BindingDef, binding_id)
    if binding is None:
        raise DomainError("queues.binding_not_found", "Binding nie istnieje.", status=404)
    await session.delete(binding)
    await session.commit()


async def create_dlq(session: Any, ref: str) -> dict[str, Any]:
    """„Utwórz DLQ”: exchange `{q}.dlx` + kolejka `{q}.dlq` z bindingiem i argumenty DLX na `{q}`."""
    queue = await get_queue(session, ref)
    assert queue is not None
    dlx, dlq = f"{queue.slug}.dlx", f"{queue.slug}.dlq"
    await ensure_exchange(
        session, queue.owner_id, {"name": dlx, "type": "direct"}, system=queue.system
    )
    if await get_queue_by_slug(session, dlq, required=False) is None:
        await create_queue(
            session,
            queue.owner_id,
            {"slug": dlq, "name": dlq, "system": queue.system, "dead_letter_of": queue.slug},
            raw_slug=True,
        )
    await create_binding(session, queue.owner_id, dlx, dlq, queue.slug)
    args = {
        **queue.arguments,
        "x-dead-letter-exchange": dlx,
        "x-dead-letter-routing-key": queue.slug,
    }
    await configure_queue(session, queue.slug, {"arguments": args})
    return {"exchange": dlx, "queue": dlq, "routing_key": queue.slug}
