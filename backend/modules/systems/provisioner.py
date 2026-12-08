"""Provisioning: generuje i utrzymuje usługi CRUD oraz kanały pary (obiekt, system).

Slug kanału pary powstaje z nazwy API systemu w chwili przypięcia i idzie za nią przy
zmianie tej nazwy, więc parę łączymy po realnych encjach (managed_object + system),
a nie przez zgadywanie nazwy ze świeżego klucza.
"""

from typing import Any

from sqlalchemy import select

from modules.events import TopicDef, create_topic, delete_topic, list_topics
from modules.objects import ObjectDef, relations_of
from modules.queues import (
    QueueDef,
    create_dlq,
    create_queue,
    delete_exchange,
    delete_queue,
    get_exchange,
    get_queue_by_slug,
    list_queues,
)
from modules.systems.crud_specs import (
    _rest_specs,
    _soap_specs,
    exchange_name,
    queue_slug,
    rest_slug,
    soap_slug,
    topic_slug,
)
from modules.systems.endpoints import (
    create_endpoint,
    delete_endpoint,
    list_endpoints,
    update_endpoint,
)
from modules.systems.models import ServiceDef, SystemDef
from modules.systems.service import create_service, delete_service, get_system_by_slug

_KEPT_KEYS = ("fault",)


class ObjectCrudProvisioner:
    """Generuje i utrzymuje mocki CRUD oraz kanały dla każdej pary (obiekt, system)."""

    @staticmethod
    async def _pair(
        session: Any, key: str, system_slug: str
    ) -> tuple[TopicDef | None, QueueDef | None]:
        """Rzeczywiste kanały pary (temat i kolejka), także po zmianie nazwy API systemu."""
        topic = next(
            (t for t in await list_topics(session, system_slug) if t.managed_object == key), None
        )
        queue = next(
            (q for q in await list_queues(session, system_slug) if q.managed_object == key), None
        )
        return topic, queue

    @staticmethod
    async def _drop_queue(session: Any, queue: QueueDef) -> None:
        """Kolejka pary razem z jej DLQ, DLX i exchange pary."""
        await delete_queue(session, queue.id, force=True)
        dlq = await get_queue_by_slug(session, f"{queue.slug}.dlq", required=False)
        if dlq is not None:
            await delete_queue(session, dlq.id, force=True)
        for name in {queue.exchange, f"{queue.slug}.dlx"}:
            if name and await get_exchange(session, name, required=False) is not None:
                await delete_exchange(session, name)

    async def provision(
        self, session: Any, obj: ObjectDef, system_slug: str, *, dead_letter: bool = True
    ) -> None:
        system = await get_system_by_slug(session, system_slug)
        assert system is not None
        topic, queue = await self._pair(session, obj.key, system_slug)
        if topic is None:
            topic = await create_topic(
                session,
                obj.owner_id,
                topic_slug(obj.key, system_slug),
                name=f"{obj.name}: topic",
                system=system_slug,
                managed_object=obj.key,
                config={"dead_letter": dead_letter},
            )
        if queue is None:
            queue = await create_queue(
                session,
                obj.owner_id,
                {
                    "slug": queue_slug(obj.key, system_slug),
                    "name": f"{obj.name}: kolejka",
                    "exchange": exchange_name(obj.key, system_slug),
                    "routing_key": obj.key,
                    "durable": True,
                    "system": system_slug,
                    "managed_object": obj.key,
                },
            )
            if dead_letter:
                await create_dlq(session, queue.slug)
        t_slug, q_slug = topic.slug, queue.slug
        rels = await relations_of(session, obj)
        for slug, typ, specs in (
            (rest_slug(obj.key), "rest", _rest_specs(obj, t_slug, q_slug, rels)),
            (soap_slug(obj.key), "soap", _soap_specs(obj, t_slug, q_slug, rels)),
        ):
            existing = await session.scalar(
                select(ServiceDef).where(ServiceDef.system_id == system.id, ServiceDef.slug == slug)
            )
            if existing is not None:
                continue
            svc = await create_service(
                session,
                obj.owner_id,
                system_slug,
                {
                    "slug": slug,
                    "type": typ,
                    "description": f"Standardowe {typ.upper()} CRUD dla {obj.name}",
                },
                managed_object=obj.key,
            )
            for method, path, spec in specs:
                await create_endpoint(
                    session,
                    obj.owner_id,
                    svc.id,
                    {"method": method, "path": path, "spec": spec},
                    managed_object=obj.key,
                    force=True,
                )

    async def sync(self, session: Any, obj: ObjectDef) -> None:
        """Doprowadza wygenerowane CRUD-y we wszystkich systemach pary do aktualnych pól i relacji:
        dodaje brakujące endpointy (nowa relacja), usuwa zbędne (relacja zniknęła), resztę aktualizuje.
        Usługi pary są tylko do odczytu, więc każdy ich endpoint jest wygenerowany."""
        rels = await relations_of(session, obj)
        for svc in await self._managed(session, obj.key):
            system = await session.get(SystemDef, svc.system_id)
            if system is None:
                continue
            topic, queue = await self._pair(session, obj.key, system.slug)
            t_slug = topic.slug if topic is not None else ""
            q_slug = queue.slug if queue is not None else ""
            specs = (
                _rest_specs(obj, t_slug, q_slug, rels)
                if svc.type == "rest"
                else _soap_specs(obj, t_slug, q_slug, rels)
            )
            wanted = {(m, p): sp for m, p, sp in specs}
            for ep in await list_endpoints(session, svc.id):
                spec = wanted.pop((ep.method, ep.path), None)
                if spec is None:
                    await delete_endpoint(session, ep.id, force=True)
                else:
                    # awaria ustawiona na endpoincie (`spec.fault`) to stan testu, nie definicja
                    kept = {k: ep.spec_json[k] for k in _KEPT_KEYS if k in (ep.spec_json or {})}
                    await update_endpoint(session, ep.id, {"spec": {**spec, **kept}}, force=True)
            for (method, path), spec in wanted.items():
                await create_endpoint(
                    session,
                    obj.owner_id,
                    svc.id,
                    {"method": method, "path": path, "spec": spec},
                    managed_object=obj.key,
                    force=True,
                )

    async def unprovision(self, session: Any, obj: ObjectDef, system_slug: str) -> None:
        """Usuwa zasoby wydzielone dla pary (obiekt, system); cudze usługi i kanały zostają."""
        system = await get_system_by_slug(session, system_slug, required=False)
        for svc in await self._managed(session, obj.key):
            if system is not None and svc.system_id == system.id:
                await delete_service(session, svc.id, force=True)
        topic, queue = await self._pair(session, obj.key, system_slug)
        if topic is not None:
            await delete_topic(session, topic.slug, force=True)
        if queue is not None:
            await self._drop_queue(session, queue)

    async def deprovision(self, session: Any, obj: ObjectDef) -> None:
        """Usuwa wszystkie wygenerowane usługi oraz kanały wszystkich par tego obiektu."""
        for svc in await self._managed(session, obj.key):
            await delete_service(session, svc.id, force=True)
        for topic in [t for t in await list_topics(session) if t.managed_object == obj.key]:
            await delete_topic(session, topic.slug, force=True)
        for queue in [q for q in await list_queues(session) if q.managed_object == obj.key]:
            await self._drop_queue(session, queue)

    async def describe(self, session: Any, obj: ObjectDef, system_slug: str) -> dict[str, Any]:
        info: dict[str, Any] = {
            "system": system_slug,
            "rest": None,
            "soap": None,
            "topic": None,
            "queue": None,
        }
        if not system_slug:
            return info
        for svc in await self._managed(session, obj.key):
            system = await session.get(SystemDef, svc.system_id)
            if system is None or system.slug != system_slug:
                continue
            eps = await list_endpoints(session, svc.id)
            if svc.type == "rest":
                base = f"/mock/{system_slug}/{svc.slug}"
                info["rest"] = {
                    "service_id": svc.id,
                    "service_slug": svc.slug,
                    "base_url": base,
                    "readonly": True,
                    "endpoints": [
                        {"id": e.id, "method": e.method, "path": e.path, "url": f"{base}{e.path}"}
                        for e in eps
                    ],
                }
            else:
                info["soap"] = {
                    "service_id": svc.id,
                    "service_slug": svc.slug,
                    "url": f"/soap/{system_slug}/{svc.slug}",
                    "readonly": True,
                    "operations": [{"id": e.id, "name": e.path} for e in eps],
                }
        topic, queue = await self._pair(session, obj.key, system_slug)
        if topic is not None:
            info["topic"] = topic.public()
        if queue is not None:
            info["queue"] = queue.public()
        return info

    @staticmethod
    async def _managed(session: Any, key: str) -> list[ServiceDef]:
        return list(
            await session.scalars(select(ServiceDef).where(ServiceDef.managed_object == key))
        )
