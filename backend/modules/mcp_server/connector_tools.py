"""Narzędzia łącznika: połączone operacje B (REST i SOAP przez potok, temat i kolejka jako publikacja)."""

from typing import Any

from modules.connectors import ConnectorDef
from modules.mapping import infer_schema
from modules.mcp_server.naming import clean
from modules.mcp_server.schemas import (
    McpTool,
    describe,
    named,
    object_schema,
    path_params,
    queue_schema,
    topic_schema,
)


def _sample_schema(sample: Any) -> dict[str, Any]:
    """Schemat z przykładu JSON operacji (D38). Bez przykładu dowolny obiekt."""
    return {"type": "object"} if sample in (None, "", {}) else infer_schema(sample)


def _rest(op: dict[str, Any]) -> tuple[str, dict[str, Any], str]:
    method, path = str(op.get("method", "POST")), str(op.get("path") or "/")
    names = path_params(path)
    properties: dict[str, Any] = {n: {"type": "string"} for n in names}
    properties |= {str(q): {"type": "string"} for q in op.get("query") or []}
    if method in ("POST", "PUT", "PATCH", "QUERY"):
        properties["body"] = _sample_schema(op.get("request"))
    return f"{method.lower()}_{path}", object_schema(properties, names), f"{method} {path}"


def _tool(conn: ConnectorDef, svc: dict[str, Any], op: dict[str, Any]) -> McpTool:
    kind = str(svc["kind"])
    ref = {"connector": conn.slug, "service": svc["slug"], "operation": op["id"]}
    auth = (svc.get("auth") or {}) if kind == "rest" else {}
    header = str(auth.get("header", ""))
    if kind == "rest":
        suffix, schema, label = _rest(op)
    elif kind == "soap":
        suffix = str(op.get("operation") or "")
        schema = object_schema({"body": _sample_schema(op.get("request"))})
        label = f"Operacja SOAP {suffix}"
    else:
        suffix = str(op.get("topic") if kind == "kafka" else op.get("queue"))
        schema = topic_schema() if kind == "kafka" else queue_schema()
        if op.get("request") not in (None, "", {}):
            schema["properties"]["payload"] = _sample_schema(op.get("request"))
        channel = "temat" if kind == "kafka" else "kolejkę"
        label = f"Wysłanie komunikatu na {channel} {suffix}. Odpowiedź nie wraca do narzędzia"
    name = str(op.get("name") or "")
    return McpTool(
        name=clean(str(svc["slug"]), suffix),
        description=describe(
            name if name != label else "", op.get("description") or conn.description, label
        ),
        input_schema=schema,
        kind=kind,
        group=f"service:{svc['id']}",
        group_label=str(svc.get("name") or svc["slug"]),
        ref=ref,
        auth=((header, str(auth.get("expected", ""))),) if header else (),
    )


def connector_tools(conn: ConnectorDef) -> list[McpTool]:
    """Operacja bez połączenia nie daje narzędzia: nie ma czego wywołać."""
    routed = {r.get("exposed_op") for r in conn.routes or []}
    return named(
        [
            _tool(conn, svc, op)
            for svc in (conn.exposed or {}).get("services") or []
            for op in svc.get("operations") or []
            if op["id"] in routed
        ]
    )
