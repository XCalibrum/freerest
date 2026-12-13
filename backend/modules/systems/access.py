"""Kontrakt systemu dla klienta: adresy usług i endpointów, kanały, exchange, brokery (W1, widok systemu)."""

from typing import Any
from urllib.parse import urlsplit

from app.core.config import advertised_host, get_settings, public_host
from modules.amqp_wire import amqp_status
from modules.events import list_topics
from modules.kafka_wire import wire_status
from modules.objects import list_objects
from modules.queues import list_exchanges, list_queues
from modules.systems.endpoints import list_endpoints
from modules.systems.service import get_system, list_services

_LOCAL = {"localhost", "127.0.0.1", "::1", "[::1]", "0.0.0.0"}  # noqa: S104 — porównanie, nie bind


def public_base(request_base: str) -> str:
    """Adres API do podania testowanej aplikacji. Wejście przez localhost (UI, proxy Vite) zamieniamy na
    host publiczny (ustawienie w UI albo `FREEREST_PUBLIC_HOST`, domyślnie nazwa komputera) i port API —
    taki adres działa też z innych maszyn."""
    settings = get_settings()
    parts = urlsplit(request_base)
    host = public_host()
    if host:
        return f"{parts.scheme or 'http'}://{host}:{settings.api_port}"
    if (parts.hostname or "") in _LOCAL:
        return f"{parts.scheme or 'http'}://{advertised_host()}:{settings.api_port}"
    return request_base.rstrip("/")


def brokers() -> dict[str, str]:
    """Adresy brokerów wbudowanych we freerest: `bootstrap.servers` Kafki i URL AMQP (z loginem mocka —
    to dane do skopiowania, nie sekret). `*_error` mówi, czemu broker nie wystartował."""
    kafka, amqp = wire_status(), amqp_status()
    return {
        "kafka": kafka["bootstrap"],
        "kafka_error": kafka["error"],
        "rabbitmq": amqp["url"],
        "rabbitmq_error": amqp["error"],
    }


async def system_access(session: Any, system_ref: str) -> dict[str, Any]:
    """Jak się dostać do systemu: adresy usług i endpointów oraz kanały, które ten system udostępnia."""
    system = await get_system(session, system_ref)
    services: list[dict[str, Any]] = []
    for service in await list_services(session, system.id):
        prefix = "/soap/" if service.type == "soap" else "/mock/"
        base = f"{prefix}{system.slug}/{service.slug}"
        endpoints: list[dict[str, Any]] = []
        for endpoint in await list_endpoints(session, service.id):
            spec = endpoint.spec_json or {}
            auth = spec.get("auth") or {}
            publish = spec.get("publish") or {}
            endpoints.append(
                {
                    "id": endpoint.id,
                    "method": endpoint.method,
                    "path": endpoint.path,
                    # SOAP ma jeden adres, nazwa operacji jedzie w kopercie, nie w ścieżce
                    "url": base if service.type == "soap" else f"{base}{endpoint.path}",
                    "auth_header": str(auth.get("header", "")),
                    "auth_expected": str(auth.get("expected", "")),
                    "publish_topic": str(publish.get("topic", "") or ""),
                    "publish_queue": str(publish.get("queue", "") or ""),
                    # wysyłka zwrotna: tylko format, adres z tokenem odbiorcy zostaje w definicji
                    "publish_webhook": str((publish.get("webhook") or {}).get("format") or "json")
                    if isinstance(publish.get("webhook"), dict)
                    else "",
                    "fault_mode": str((spec.get("fault") or {}).get("mode", "ok")),
                    "managed_object": endpoint.managed_object,
                }
            )
        services.append(
            {
                "id": service.id,
                "slug": service.slug,
                "description": service.description,
                "fault_mode": service.public()["fault_mode"],
                "type": service.type,
                "base_url": base,
                "managed_object": service.managed_object,
                "readonly": bool(service.managed_object),
                "endpoints": endpoints,
            }
        )
    return {
        "system": system.public(),
        "services": services,
        "topics": [t.public() for t in await list_topics(session, system.slug)],
        "queues": [q.public() for q in await list_queues(session, system.slug)],
        "exchanges": [e.public() for e in await list_exchanges(session, system.slug)],
        "objects": [o.public() for o in await list_objects(session, system=system.slug)],
        "brokers": brokers(),
    }


async def systems_summary(session: Any) -> dict[str, dict[str, int]]:
    """Ile czego wystawia każdy system (do kafelków wykazu): endpointy REST, operacje SOAP,
    tematy Kafki i kolejki RabbitMQ (bez DLT/DLQ). Klucz to slug systemu."""
    from sqlalchemy import func, select

    from modules.systems.models import EndpointDef, ServiceDef, SystemDef

    out: dict[str, dict[str, int]] = {}
    ids: dict[str, str] = {}
    for system in await session.scalars(select(SystemDef)):
        out[system.slug] = {"rest": 0, "soap": 0, "kafka": 0, "rabbit": 0}
        ids[system.id] = system.slug
    rows = await session.execute(
        select(ServiceDef.system_id, ServiceDef.type, func.count(EndpointDef.id))
        .join(EndpointDef, EndpointDef.service_id == ServiceDef.id)
        .group_by(ServiceDef.system_id, ServiceDef.type)
    )
    for system_id, kind, count in rows:
        slug = ids.get(system_id)
        if slug and kind in ("rest", "soap"):
            out[slug][kind] += int(count)
    for topic in await list_topics(session):
        if topic.system in out and not topic.dead_letter_of:
            out[topic.system]["kafka"] += 1
    for queue in await list_queues(session):
        if queue.system in out and not queue.dead_letter_of:
            out[queue.system]["rabbit"] += 1
    return out
