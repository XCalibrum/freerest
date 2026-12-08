"""Logika systemów, usług i endpointów."""

from typing import Any

from sqlalchemy import delete, select

from app.core.errors import DomainError, ValidationFailed
from app.core.text import slugify
from modules.events import delete_system_topics, rename_topic_system
from modules.objects import (
    ObjectDef,
    assign_object,
    rename_object_system,
    unassign_object,
    unassign_object_system,
)
from modules.queues import delete_system_queues, rename_queue_system
from modules.systems.faults import apply_fault
from modules.systems.models import EndpointDef, ServiceDef, SystemDef


async def create_system(
    session: Any,
    owner_id: str,
    name: str,
    description: str = "",
    slug: str | None = None,
    folder: str = "",
) -> SystemDef:
    slug = slugify(slug or name)
    if not slug:
        raise ValidationFailed(["nazwa systemu musi dawać się zamienić na klucz"])
    if await get_system_by_slug(session, slug, required=False) is not None:
        raise DomainError("systems.slug_taken", f"System „{slug}” już istnieje.")
    system = SystemDef(
        slug=slug, name=name, description=description, folder=folder, owner_id=owner_id
    )
    session.add(system)
    await session.commit()
    return system


async def get_system_by_slug(session: Any, slug: str, required: bool = True) -> SystemDef | None:
    system = await session.scalar(select(SystemDef).where(SystemDef.slug == slug))
    if system is None and required:
        raise DomainError("systems.not_found", f"System „{slug}” nie istnieje.", status=404)
    return system


async def get_system(session: Any, ref: str) -> SystemDef:
    """System po kluczu (slug) albo po identyfikatorze — UI linkuje slugiem."""
    found = await session.get(SystemDef, ref)
    if found is None:
        found = await get_system_by_slug(session, ref, required=False)
    if found is None:
        raise DomainError("systems.not_found", f"System „{ref}” nie istnieje.", status=404)
    return found


async def list_systems(session: Any) -> list[SystemDef]:
    return list(await session.scalars(select(SystemDef).order_by(SystemDef.slug)))


async def update_system(session: Any, system_id: str, patch: dict[str, Any]) -> SystemDef:
    system = await get_system(session, system_id)
    if "name" in patch:
        system.name = str(patch["name"])
    if "description" in patch:
        system.description = str(patch["description"])
    if "folder" in patch:
        system.folder = str(patch["folder"])
    if "mcp_enabled" in patch:
        system.mcp_enabled = bool(patch["mcp_enabled"])
    if "mcp_excluded" in patch:
        system.mcp_excluded = sorted({str(k) for k in patch["mcp_excluded"] or []})
    if "slug" in patch:
        # nazwa API to klucz w adresie (/mock/{system}/... i /api/systems/{system}); zmiana przenosi adres
        slug = slugify(str(patch["slug"] or ""))
        if not slug:
            raise ValidationFailed(["nazwa API systemu musi dawać się zamienić na klucz"])
        if slug != system.slug:
            if await get_system_by_slug(session, slug, required=False) is not None:
                raise DomainError(
                    "systems.slug_taken", f"System „{slug}” już istnieje.", status=409
                )
            old = system.slug
            system.slug = slug
            await session.flush()
            await rename_topic_system(session, old, slug)
            await rename_queue_system(session, old, slug)
            await rename_object_system(session, old, slug)
            # specyfikacje wygenerowanych CRUD-ów wskazują slugi kanałów — odświeżamy je
            # dla wszystkich obiektów przypiętych do tego systemu
            from modules.systems.provisioner import ObjectCrudProvisioner

            for obj in await session.scalars(select(ObjectDef)):
                if slug in (obj.systems or []):
                    await ObjectCrudProvisioner().sync(session, obj)
    await session.commit()
    return system


async def delete_system(session: Any, system_id: str) -> None:
    system = await get_system(session, system_id)
    for service in await list_services(session, system.id):
        await session.execute(delete(EndpointDef).where(EndpointDef.service_id == service.id))
        await session.delete(service)
    await delete_system_topics(session, system.slug)
    await delete_system_queues(session, system.slug)
    await unassign_object_system(session, system.slug)
    await session.delete(system)
    await session.commit()


async def attach_object(
    session: Any, system_slug: str, object_key: str, *, dead_letter: bool = True
) -> dict[str, Any]:
    """Przypnij istniejący obiekt do tego systemu + wygeneruj mocki CRUD tej pary (z DLT/DLQ)."""
    system = await get_system_by_slug(session, system_slug)
    obj = await assign_object(session, object_key, system.slug, dead_letter=dead_letter)
    return obj.public()


async def detach_object(session: Any, system_slug: str, object_key: str) -> None:
    """Odłącz obiekt od systemu i usuń zasoby wydzielone dla tej pary."""
    system = await get_system_by_slug(session, system_slug)
    await unassign_object(session, object_key, system.slug)


async def create_service(
    session: Any, owner_id: str, system_slug: str, body: dict[str, Any], *, managed_object: str = ""
) -> ServiceDef:
    system = await get_system_by_slug(session, system_slug)
    assert system is not None
    slug = slugify(str(body.get("slug") or body.get("name") or ""))
    if not slug:
        raise ValidationFailed(["nazwa usługi musi dawać się zamienić na klucz"])
    existing = await session.scalar(
        select(ServiceDef).where(ServiceDef.system_id == system.id, ServiceDef.slug == slug)
    )
    if existing is not None:
        raise DomainError("systems.slug_taken", f"Usługa „{slug}” w tym systemie już istnieje.")
    service = ServiceDef(
        system_id=system.id,
        slug=slug,
        owner_id=owner_id,
        managed_object=slugify(managed_object),
    )
    _apply_service_patch(service, body, allow_type=True)
    session.add(service)
    await session.commit()
    return service


_SERVICE_TYPES = frozenset({"rest", "soap"})


def _apply_service_patch(
    service: ServiceDef, patch: dict[str, Any], *, allow_type: bool = False
) -> None:
    """Typ rest|soap ustala się tylko przy tworzeniu. Potem jest plombą technologii kanału."""
    if "type" in patch:
        kind = str(patch["type"] or "rest")
        if kind not in _SERVICE_TYPES:
            raise ValidationFailed([f"typ usługi musi być rest albo soap, a nie „{kind}”"])
        if allow_type:
            service.type = kind
        elif kind != service.type:
            raise DomainError(
                "systems.type_locked",
                "Typ usługi ustala się przy tworzeniu i nie da się go zmienić.",
                status=409,
            )
    fault_keys = (
        "fault_enabled",
        "fault_mode",
        "fault_status",
        "fault_code",
        "fault_message",
        "fault_delay",
        "fault_body",
        "fault_presets",
    )
    if any(key in patch for key in fault_keys):
        apply_fault(service, {key: patch[key] for key in fault_keys if key in patch})
    simple = {
        "description": str,
        "delay": str,
        "error_template": str,
        "auth_fault_status": int,
        "auth_fault_code": str,
        "auth_fault_message": str,
    }
    for field, caster in simple.items():
        if field in patch:
            setattr(service, field, caster(patch[field]))
    if "auth_fault_enabled" in patch:
        service.auth_fault_enabled = bool(patch["auth_fault_enabled"])


async def get_service(session: Any, service_id: str) -> ServiceDef:
    service = await session.get(ServiceDef, service_id)
    if service is None:
        raise DomainError("systems.service_not_found", "Usługa nie istnieje.", status=404)
    return service


async def get_service_by_slug(session: Any, system_slug: str, service_slug: str) -> ServiceDef:
    system = await get_system_by_slug(session, system_slug)
    service = await session.scalar(
        select(ServiceDef).where(ServiceDef.system_id == system.id, ServiceDef.slug == service_slug)
    )
    if service is None:
        raise DomainError(
            "systems.service_not_found", f"Usługa „{service_slug}” nie istnieje.", status=404
        )
    return service


async def list_services(session: Any, system_id: str) -> list[ServiceDef]:
    return list(
        await session.scalars(
            select(ServiceDef).where(ServiceDef.system_id == system_id).order_by(ServiceDef.slug)
        )
    )


async def update_service(
    session: Any, service_id: str, patch: dict[str, Any], *, force: bool = False
) -> ServiceDef:
    service = await get_service(session, service_id)
    if service.managed_object and not force:
        raise DomainError(
            "systems.readonly",
            "Usługa wygenerowana dla obiektu jest tylko do podglądu.",
            status=403,
        )
    if "slug" in patch:
        await _rename_service(session, service, str(patch["slug"] or ""))
    _apply_service_patch(service, patch)
    await session.commit()
    return service


async def _rename_service(session: Any, service: ServiceDef, name: str) -> None:
    """Nazwa usługi to jej slug w adresie (/mock/{system}/{usługa}); zmiana przenosi adres."""
    slug = slugify(name)
    if not slug:
        raise ValidationFailed(["nazwa usługi musi dawać się zamienić na klucz"])
    if slug == service.slug:
        return
    taken = await session.scalar(
        select(ServiceDef).where(ServiceDef.system_id == service.system_id, ServiceDef.slug == slug)
    )
    if taken is not None:
        raise DomainError(
            "systems.slug_taken", f"Usługa „{slug}” w tym systemie już istnieje.", status=409
        )
    service.slug = slug


async def delete_service(session: Any, service_id: str, *, force: bool = False) -> None:
    service = await get_service(session, service_id)
    if service.managed_object and not force:
        raise DomainError(
            "systems.readonly",
            "Usługa wygenerowana dla obiektu jest tylko do podglądu.",
            status=403,
        )
    await session.execute(delete(EndpointDef).where(EndpointDef.service_id == service.id))
    await session.delete(service)
    await session.commit()
