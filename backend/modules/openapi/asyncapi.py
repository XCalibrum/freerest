"""Konwerter AsyncAPI 2.x/3.0 na paczkę freerest: kanały → tematy Kafki albo kolejki i exchange Rabbit.

Konfiguracja brokera z bindingów: Kafka (`partitions`, `replicas`, `topicConfiguration`),
AMQP (`exchange` z typem, `queue` z flagami, `is: routingKey|queue`). Schemat payloadu wiadomości
staje się JSON Schema tematu (walidacja przy publikacji), schematy z `components` — obiektami."""

from typing import Any

from app.core.errors import DomainError
from app.core.text import channel_name, slugify
from modules.openapi.converter import _load_any
from modules.openapi.schema import Resolver, fields_of, inline, type_of

_EXCHANGE_TYPES = ("direct", "topic", "fanout", "headers")


def _messages(r: Resolver, channel: dict[str, Any], doc: dict[str, Any], v3: bool) -> list[Any]:
    if v3:
        return [r.ref(m) for m in (channel.get("messages") or {}).values()]
    out = []
    for kind in ("publish", "subscribe"):
        msg = r.ref((channel.get(kind) or {}).get("message") or {})
        out += [r.ref(m) for m in msg.get("oneOf", [msg])] if msg else []
    return out


def _kafka(name: str, bind: dict[str, Any], schema: Any) -> dict[str, Any]:
    cfg: dict[str, Any] = {}
    if bind.get("partitions"):
        cfg["partitions"] = int(bind["partitions"])
    if bind.get("replicas"):
        cfg["replication_factor"] = min(int(bind["replicas"]), 3)
    tc = bind.get("topicConfiguration") or {}
    policy = tc.get("cleanup.policy")
    if policy:
        cfg["cleanup_policy"] = ",".join(policy) if isinstance(policy, list) else str(policy)
    for src, dst in (
        ("retention.ms", "retention_ms"),
        ("retention.bytes", "retention_bytes"),
        ("max.message.bytes", "max_message_bytes"),
    ):
        if src in tc:
            cfg[dst] = int(tc[src])
    if schema:
        cfg["schema"] = schema
    return {"slug": name, "name": name, "config": cfg}


def _amqp(name: str, bind: dict[str, Any], pkg: dict[str, Any]) -> None:
    ex = bind.get("exchange") or {}
    q = bind.get("queue") or {}
    queue = channel_name(q.get("name") or name)
    pkg["queues"].append(
        {
            "slug": queue,
            "name": queue,
            "durable": bool(q.get("durable", True)),
            "exclusive": bool(q.get("exclusive", False)),
            "auto_delete": bool(q.get("autoDelete", False)),
        }
    )
    if ex.get("name"):
        typ = str(ex.get("type", "direct"))
        pkg["exchanges"].append(
            {
                "name": ex["name"],
                "type": typ if typ in _EXCHANGE_TYPES else "direct",
                "durable": bool(ex.get("durable", True)),
                "auto_delete": bool(ex.get("autoDelete", False)),
            }
        )
        pkg["bindings"].append({"exchange": ex["name"], "queue": queue, "routing_key": name})


def convert_asyncapi(definition: str, system_slug: str) -> dict[str, Any]:
    doc = _load_any(definition)
    version = str(doc.get("asyncapi", ""))
    if not version:
        raise DomainError("openapi.bad_format", "To nie jest dokument AsyncAPI.")
    v3 = version.startswith("3")
    r = Resolver(doc)
    servers = list((doc.get("servers") or {}).values())
    default_proto = str((servers[0] if servers else {}).get("protocol", "kafka")).lower()
    pkg: dict[str, Any] = {"topics": [], "queues": [], "exchanges": [], "bindings": []}
    for key, raw in (doc.get("channels") or {}).items():
        channel = r.ref(raw) or {}
        name = channel_name(str(channel.get("address") or key) if v3 else key)
        bindings = channel.get("bindings") or {}
        proto = "amqp" if "amqp" in bindings else "kafka" if "kafka" in bindings else default_proto
        msgs = _messages(r, channel, doc, v3)
        payload = r.ref(msgs[0].get("payload")) if len(msgs) == 1 else None
        schema = inline(r, payload) if payload else None
        if proto.startswith("amqp"):
            _amqp(name, bindings.get("amqp") or {}, pkg)
        else:
            pkg["topics"].append(_kafka(name, bindings.get("kafka") or {}, schema))
    if not pkg["topics"] and not pkg["queues"]:
        raise DomainError("openapi.no_channels", "AsyncAPI nie ma żadnego kanału.")
    schemas = ((doc.get("components") or {}).get("schemas")) or {}
    objects = [
        {"key": slugify(n), "name": n, "fields": fields_of(r, s)}
        for n, s in schemas.items()
        if type_of(r.flat(s)) == "object" and fields_of(r, s)
    ]
    info = doc.get("info") or {}
    hosts = ", ".join(f"{s.get('url') or s.get('host')} ({s.get('protocol')})" for s in servers)
    return {
        "system": {
            "slug": system_slug,
            "name": str(info.get("title") or system_slug),
            "description": f"AsyncAPI {version}, wersja {info.get('version', '?')}"
            + (f"; serwery: {hosts}" if hosts else ""),
        },
        "objects": objects,
        "services": [],
        "endpoints": [],
        **pkg,
    }
