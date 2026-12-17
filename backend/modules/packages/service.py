"""Logika paczek: format JSON, stosowanie do bazy, lista seedów ze stanem instalacji."""

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.core.db import utcnow
from app.core.errors import DomainError
from app.core.text import channel_name
from modules.events import configure_topic, create_topic, get_topic, list_topics, update_topic
from modules.objects import assign_object, create_object, create_record, list_objects
from modules.packages import channels, ports
from modules.packages.models import PackageInstall
from modules.queues import (
    configure_queue,
    create_binding,
    create_queue,
    ensure_exchange,
    get_exchange,
    get_queue_by_slug,
    list_bindings,
    list_exchanges,
    list_queues,
    update_queue,
)
from modules.systems import (
    create_endpoint,
    create_service,
    create_system,
    delete_system,
    get_system_by_slug,
    list_endpoints,
    list_services,
)

SEEDS_DIR = Path(__file__).parent / "seeds"


async def _apply_channels(session: Any, owner_id: str, slug: str, pkg: dict[str, Any]) -> None:
    """Tematy (z konfiguracją W7), exchange, kolejki z argumentami i bindingi — w tej kolejności."""
    for topic in pkg.get("topics", []):
        info = topic if isinstance(topic, dict) else {"slug": str(topic)}
        key = channel_name(str(info.get("slug", "")))
        if not key or info.get("dead_letter_of"):
            continue  # tematy DLT/retry powstają z konfiguracji tematu źródłowego
        config = info.get("config") if isinstance(info.get("config"), dict) else None
        if await get_topic(session, key, required=False) is not None:
            # kanał już istnieje (przeinstalowanie paczki) — tylko potwierdzamy właściciela
            await update_topic(session, key, {"system": slug})
            if config:
                await configure_topic(session, key, config)
            continue
        await create_topic(
            session, owner_id, key, str(info.get("name", key)), system=slug, config=config
        )
    for ex in pkg.get("exchanges", []):
        await ensure_exchange(session, owner_id, dict(ex), system=slug)
    for queue in pkg.get("queues", []):
        body = dict(queue) if isinstance(queue, dict) else {"slug": str(queue)}
        raw = bool(body.get("dead_letter_of"))
        key = str(body.get("slug", "")) if raw else channel_name(str(body.get("slug", "")))
        if not key:
            continue
        if await get_queue_by_slug(session, key, required=False) is not None:
            await update_queue(session, key, {"system": slug})
            if "arguments" in body or "config" in body:
                broker = {"arguments": body.get("arguments") or {}, **(body.get("config") or {})}
                await configure_queue(session, key, broker)
            continue
        body.update({"slug": key, "system": slug})
        await create_queue(session, owner_id, body, raw_slug=raw)
    for b in pkg.get("bindings", []):
        await create_binding(
            session,
            owner_id,
            str(b.get("exchange", "")),
            str(b.get("queue", "")),
            str(b.get("routing_key", "")),
            b.get("arguments") or None,
        )


async def list_seeds(session: Any) -> list[dict[str, Any]]:
    """Paczki z katalogu `seeds` plus informacja, czy już je zastosowano w tej bazie."""
    installed = {
        p.slug: p
        for p in await session.scalars(select(PackageInstall).order_by(PackageInstall.slug))
    }
    out: list[dict[str, Any]] = []
    for file in sorted(SEEDS_DIR.glob("*.json")):
        pkg = json.loads(file.read_text(encoding="utf-8"))
        system = pkg.get("system", {})
        slug = str(system.get("slug", file.stem))
        mark = installed.get(slug)
        out.append(
            {
                "slug": slug,
                "name": str(system.get("name", file.stem)),
                "description": str(system.get("description", "")),
                "installed": mark is not None,
                "installed_at": mark.installed_at.isoformat() if mark else None,
            }
        )
    return out


async def mark_installed(session: Any, owner_id: str, slug: str) -> PackageInstall:
    """Zapisuje odświeża ślad instalacji paczki (ponowna instalacja przesuwa czas)."""
    mark = await session.scalar(select(PackageInstall).where(PackageInstall.slug == slug))
    if mark is None:
        mark = PackageInstall(slug=slug, owner_id=owner_id)
        session.add(mark)
    mark.installed_at = utcnow()
    await session.commit()
    return mark


def read_seed(slug: str) -> dict[str, Any]:
    file = SEEDS_DIR / f"{slug}.json"
    if not file.exists():
        raise DomainError("packages.not_found", f"Paczka „{slug}” nie istnieje.", status=404)
    return json.loads(file.read_text(encoding="utf-8"))


async def get_package(session: Any, slug: str) -> dict[str, Any]:
    """Zawartość paczki plus stan instalacji (plomba w UI)."""
    pkg = read_seed(slug)
    mark = await session.scalar(select(PackageInstall).where(PackageInstall.slug == slug))
    return {
        **pkg,
        "installed": mark is not None,
        "installed_at": mark and mark.installed_at.isoformat(),
    }


async def _ensure_free(session: Any, names: list[str]) -> None:
    """Nowe nazwy kanałów nie mogą być zajęte: import przepiąłby cudzy temat lub kolejkę."""
    taken = [
        n
        for n in names
        if await get_topic(session, n, required=False) is not None
        or await get_queue_by_slug(session, n, required=False) is not None
        or await get_exchange(session, n, required=False) is not None
    ]
    if taken:
        raise DomainError(
            "packages.channel_taken",
            f"Kanał o tej nazwie już istnieje: {', '.join(taken)}. Wybierz inną nazwę.",
            status=409,
            issues=taken,
        )


async def apply_package(session: Any, owner_id: str, pkg: dict[str, Any]) -> dict[str, Any]:
    """Stosuje paczkę: system podmieniany w całości, obiekty/tematy bez nadpisywania, łączniki po kluczu.

    Paczka bez systemu (sam eksport łączników) zakłada tylko łączniki. Opcjonalna mapa
    `rename_channels` (stara nazwa → nowa) zakłada kanały paczki pod nowymi nazwami — kopia
    systemu obok oryginału nie przepina wtedy jego tematów i kolejek."""
    pkg = dict(pkg)
    explicit = pkg.pop("rename_channels", None) or {}
    if not isinstance(explicit, dict):
        raise DomainError(
            "packages.bad_rename", "rename_channels musi być mapą: stara → nowa nazwa."
        )
    if explicit:
        mapping = channels.full_map(pkg, explicit)
        await _ensure_free(session, list(mapping.values()))
        pkg = channels.rename(pkg, mapping)
    system_def = pkg.get("system") or {}
    slug = str(system_def.get("slug", ""))
    if not slug:
        if not pkg.get("connectors"):
            raise DomainError("packages.no_system", "Paczka nie ma systemu ani łączników.")
        warnings = await ports.connector_packager.apply(session, owner_id, pkg["connectors"])
        first = str(pkg["connectors"][0].get("slug") or "")
        return {"slug": first, "name": first, "installed": True, "warnings": warnings}
    existing = await get_system_by_slug(session, slug, required=False)
    if existing is not None:
        await delete_system(session, existing.id)
    await create_system(
        session,
        owner_id,
        system_def.get("name", slug),
        system_def.get("description", ""),
        slug,
        folder=str(system_def.get("folder", "")),
    )
    system = await get_system_by_slug(session, slug)
    system.mcp_enabled = bool(system_def.get("mcp_enabled", False))
    system.mcp_excluded = [str(k) for k in system_def.get("mcp_excluded") or []]
    await session.commit()
    for obj in pkg.get("objects", []):
        obj_key = str(obj.get("key", ""))
        try:
            await create_object(
                session,
                owner_id,
                obj.get("key", ""),
                obj.get("name", ""),
                obj.get("description", ""),
                obj.get("fields", []),
                folder=str(obj.get("folder", "")),
                publish_expand=obj.get("publish_expand"),
            )
        except DomainError as exc:
            if exc.code != "objects.key_taken":
                raise
        # obiekt z paczki tylko przypinamy do systemu: jego CRUD to usługi z paczki
        await assign_object(session, obj_key, slug, expose=False)
    service_ids: dict[str, str] = {}
    for svc in pkg.get("services", []):
        created = await create_service(session, owner_id, slug, svc)
        service_ids[created.slug] = created.id
    for ep in pkg.get("endpoints", []):
        body = {
            "method": ep.get("method", "POST"),
            "path": ep.get("path", ""),
            "spec": ep.get("spec", {}),
        }
        await create_endpoint(session, owner_id, service_ids[str(ep.get("service", ""))], body)
    await _apply_channels(session, owner_id, slug, pkg)
    for rec in pkg.get("records", []):
        try:
            await create_record(session, owner_id, rec.get("object", ""), rec.get("data", {}))
        except DomainError:
            pass  # rekordy seeda są idempotentne (unikaty)
    warnings = await ports.connector_packager.apply(session, owner_id, pkg.get("connectors") or [])
    await mark_installed(session, owner_id, slug)
    out: dict[str, Any] = {"slug": slug, "name": system.name, "installed": True}
    if pkg.get("connectors"):
        out["warnings"] = warnings
    return out


async def export_package(session: Any, slug: str) -> dict[str, Any]:
    """Eksport systemu do formatu paczki (bez rekordów, tylko konfiguracja mocków i jego kanały).

    Obiekty w paczce to te, do których odwołują się zachowania endpointów — bez nich
    ponowny import odtworzyłby mocki, które nie potrafią już zapisać rekordu."""
    system = await get_system_by_slug(session, slug)
    services: list[dict[str, Any]] = []
    endpoints: list[dict[str, Any]] = []
    used_keys: list[str] = []
    for svc in await list_services(session, system.id):
        services.append(
            {
                "slug": svc.slug,
                "type": svc.type,
                "description": svc.description,
                "delay": svc.delay,
                "fault_enabled": svc.fault_enabled,
                "fault_status": svc.fault_status,
                "fault_code": svc.fault_code,
                "fault_message": svc.fault_message,
                "fault_mode": svc.public()["fault_mode"],
                "fault_delay": svc.fault_delay,
                "fault_body": svc.fault_body,
                "fault_presets": svc.fault_presets or {},
                "error_template": svc.error_template,
                "auth_fault_enabled": svc.auth_fault_enabled,
                "auth_fault_status": svc.auth_fault_status,
                "auth_fault_code": svc.auth_fault_code,
                "auth_fault_message": svc.auth_fault_message,
            }
        )
        for ep in await list_endpoints(session, svc.id):
            spec = dict(ep.spec_json or {})
            obj_key = str((spec.get("behavior") or {}).get("object", ""))
            if obj_key and obj_key not in used_keys:
                used_keys.append(obj_key)
            endpoints.append(
                {"service": svc.slug, "method": ep.method, "path": ep.path, "spec": spec}
            )
    defs = {o.key: o for o in await list_objects(session)}
    objects = [
        {
            "key": key,
            "name": defs[key].name,
            "description": defs[key].description,
            "folder": defs[key].folder,
            "fields": [f for f in defs[key].fields_json if not f.get("hidden")],
            **({"publish_expand": defs[key].publish_expand} if defs[key].publish_expand else {}),
        }
        for key in used_keys
        if key in defs
    ]
    topics = [
        {"slug": t.slug, "name": t.name, "config": t.config}
        for t in await list_topics(session, system.slug)
        if not t.dead_letter_of
    ]
    queues = [
        {
            "slug": q.slug,
            "name": q.name,
            "description": q.description,
            "exchange": q.exchange,
            "routing_key": q.routing_key,
            "durable": q.durable,
            "queue_type": q.queue_type,
            "exclusive": q.exclusive,
            "auto_delete": q.auto_delete,
            "arguments": q.arguments,
            "config": q.config,
            "dead_letter_of": q.dead_letter_of,
        }
        for q in await list_queues(session, system.slug)
    ]
    exchanges = [
        {k: v for k, v in e.public().items() if k in ("name", "type", "durable", "auto_delete")}
        for e in await list_exchanges(session, system.slug)
    ]
    names = {e["name"] for e in exchanges}
    bindings = [
        {k: v for k, v in b.public().items() if k != "id"}
        for b in await list_bindings(session)
        if b.exchange in names
    ]
    return {
        "system": {
            "slug": system.slug,
            "name": system.name,
            "description": system.description,
            "folder": system.folder,
            "mcp_enabled": bool(system.mcp_enabled),
            "mcp_excluded": list(system.mcp_excluded or []),
        },
        "objects": objects,
        "services": services,
        "endpoints": endpoints,
        "topics": topics,
        "exchanges": exchanges,
        "queues": queues,
        "bindings": bindings,
    }
