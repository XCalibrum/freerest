"""Narzędzia systemu: endpointy REST, operacje SOAP, publikacja na temat i kolejkę.

Budowane z definicji przy każdym zapytaniu, więc zmiana w freerest widać od razu."""

from typing import Any

from modules.events import list_topics
from modules.mcp_server.naming import clean
from modules.mcp_server.schemas import (
    McpTool,
    body_schema,
    describe,
    named,
    object_schema,
    path_params,
    queue_schema,
    topic_schema,
)
from modules.queues import list_queues
from modules.systems import body_fields, list_endpoints, list_services


def _auth(spec: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    auth = spec.get("auth") or {}
    header = str(auth.get("header", ""))
    return ((header, str(auth.get("expected", ""))),) if header else ()


def _rest_tool(system: str, service: Any, endpoint: Any) -> McpTool:
    spec = endpoint.spec_json or {}
    auth_header = str((spec.get("auth") or {}).get("header", "")).lower()
    names = path_params(endpoint.path)
    properties: dict[str, Any] = {n: {"type": "string"} for n in names}
    required = list(names)
    headers: list[str] = []
    for p in spec.get("params") or []:
        if not isinstance(p, dict) or p.get("in") not in ("query", "header") or not p.get("name"):
            continue
        name = str(p["name"])
        if p["in"] == "header":
            if name.lower() == auth_header:
                continue  # uwierzytelnienie daje konfiguracja klienta MCP, nie model
            headers.append(name)
        properties[name] = {"type": "string"}
        if p.get("description"):
            properties[name]["description"] = str(p["description"])
        if p.get("required") and name not in required:
            required.append(name)
    fields, body_required = body_fields(spec)
    if endpoint.method.upper() in ("POST", "PUT", "PATCH", "QUERY"):
        properties["body"] = body_schema(fields, body_required)
        if body_required:
            required.append("body")
    return McpTool(
        name=clean(service.slug, endpoint.method.lower(), endpoint.path),
        description=describe(
            spec.get("summary"), service.description, f"{endpoint.method} {endpoint.path}"
        ),
        input_schema=object_schema(properties, required),
        kind="rest",
        group=f"service:{service.slug}",
        group_label=service.slug,
        auth=_auth(spec),
        ref={
            "system": system,
            "service": service.slug,
            "method": endpoint.method,
            "path": endpoint.path,
            "headers": headers,
        },
    )


def _soap_tool(system: str, service: Any, endpoint: Any) -> McpTool:
    spec = endpoint.spec_json or {}
    fields, required = body_fields(spec)
    return McpTool(
        name=clean(service.slug, endpoint.path),
        description=describe(
            spec.get("summary"), service.description, f"Operacja SOAP {endpoint.path}"
        ),
        input_schema=object_schema(
            {"body": body_schema(fields, required)}, ["body"] if required else None
        ),
        kind="soap",
        group=f"service:{service.slug}",
        group_label=service.slug,
        auth=_auth(spec),
        ref={"system": system, "service": service.slug, "operation": endpoint.path},
    )


async def system_tools(session: Any, system: Any) -> list[McpTool]:
    """Kolejki i tematy DLT, DLQ i retry są pomijane: to zaplecze brokera, nie interfejs systemu."""
    tools: list[McpTool] = []
    for service in await list_services(session, system.id):
        build = _soap_tool if service.type == "soap" else _rest_tool
        for endpoint in await list_endpoints(session, service.id):
            tools.append(build(system.slug, service, endpoint))
    for topic in await list_topics(session, system.slug):
        if topic.dead_letter_of:
            continue
        label = topic.name if topic.name and topic.name != topic.slug else ""
        tools.append(
            McpTool(
                name=clean("publish", topic.slug),
                description=describe(label, f"Publikacja na temat {topic.slug}"),
                input_schema=topic_schema(),
                kind="topic",
                group=f"topic:{topic.slug}",
                group_label=topic.slug,
                ref={"system": system.slug, "channel": topic.slug},
            )
        )
    for queue in await list_queues(session, system.slug):
        if queue.dead_letter_of:
            continue
        tools.append(
            McpTool(
                name=clean("send", queue.slug),
                description=describe(
                    queue.description, f"Wysłanie komunikatu na kolejkę {queue.slug}"
                ),
                input_schema=queue_schema(),
                kind="queue",
                group=f"queue:{queue.slug}",
                group_label=queue.slug,
                ref={"system": system.slug, "channel": queue.slug},
            )
        )
    return named(tools)
