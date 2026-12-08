"""Schematy operacji z definicji (do drzew mappingu łączników): żądanie i odpowiedzi per status.

OpenAPI 3.x / Swagger 2.0: ciało żądania, parametry (path/query/header) i odpowiedź każdego
statusu (także 4xx i `default`). WSDL 1.1: koperta żądania, odpowiedzi i Fault. AsyncAPI: payload
komunikatu kanału. Schematy są samodzielne (bez `$ref`)."""

from typing import Any

from modules.openapi.asyncapi import _messages as _async_messages
from modules.openapi.converter import METHODS, _json_content, _load, _load_any
from modules.openapi.schema import Resolver, inline
from modules.openapi.service import detect_format
from modules.openapi.wsdl import wsdl_operations


def _params_schema(r: Resolver, params: list[dict[str, Any]]) -> dict[str, Any] | None:
    groups: dict[str, dict[str, Any]] = {}
    for raw in params:
        p = r.ref(raw)
        where = str(p.get("in", ""))
        if where not in ("path", "query", "header"):
            continue
        schema = (
            inline(r, p.get("schema")) if p.get("schema") else {"type": p.get("type", "string")}
        )
        group = groups.setdefault(where, {"type": "object", "properties": {}, "required": []})
        group["properties"][str(p.get("name"))] = schema
        if p.get("required") or where == "path":
            group["required"].append(str(p.get("name")))
    if not groups:
        return None
    return {"type": "object", "properties": groups}


def _openapi_operations(definition: str) -> list[dict[str, Any]]:
    doc = _load(definition)
    v2 = str(doc.get("swagger", "")).startswith("2")
    r = Resolver(doc)
    out: list[dict[str, Any]] = []
    for path, raw_item in (doc.get("paths") or {}).items():
        item = r.ref(raw_item) or {}
        for method in METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            params = [*(item.get("parameters") or []), *(op.get("parameters") or [])]
            if v2:
                body = next(
                    (r.ref(p).get("schema") for p in params if r.ref(p).get("in") == "body"), None
                )
            else:
                req = r.ref(op.get("requestBody") or {})
                body = _json_content(req.get("content") or {}).get("schema")
            responses: dict[str, Any] = {}
            for status, raw_resp in (op.get("responses") or {}).items():
                resp = r.ref(raw_resp) or {}
                schema = (
                    resp.get("schema")
                    if v2
                    else _json_content(resp.get("content") or {}).get("schema")
                )
                responses[str(status)] = inline(r, schema) if schema else None
            out.append(
                {
                    "id": f"{method.upper()} {path}",
                    "kind": "rest",
                    "method": method.upper(),
                    "path": path,
                    "summary": str(op.get("summary") or op.get("operationId") or ""),
                    "request": inline(r, body) if body else None,
                    "parameters": _params_schema(r, params),
                    "responses": responses,
                }
            )
    return out


def _asyncapi_operations(definition: str) -> list[dict[str, Any]]:
    doc = _load_any(definition)
    v3 = str(doc.get("asyncapi", "")).startswith("3")
    r = Resolver(doc)
    servers = list((doc.get("servers") or {}).values())
    default_proto = str((servers[0] if servers else {}).get("protocol", "kafka")).lower()
    out: list[dict[str, Any]] = []
    for key, raw in (doc.get("channels") or {}).items():
        channel = r.ref(raw) or {}
        name = str(channel.get("address") or key) if v3 else key
        bindings = channel.get("bindings") or {}
        proto = "amqp" if "amqp" in bindings else "kafka" if "kafka" in bindings else default_proto
        msgs = _async_messages(r, channel, doc, v3)
        payload = r.ref(msgs[0].get("payload")) if msgs else None
        out.append(
            {
                "id": name,
                "kind": "rabbit" if proto.startswith("amqp") else "kafka",
                "method": "PUBLISH",
                "path": name,
                "summary": str(channel.get("description") or ""),
                "request": inline(r, payload) if payload else None,
                "parameters": None,
                "responses": {},
            }
        )
    return out


def operation_schemas(definition: str) -> list[dict[str, Any]]:
    """Lista operacji definicji: ``id``, ``kind``, ``method``, ``path``, ``summary``,
    ``request`` (schemat ciała), ``parameters`` (path/query/header) i ``responses`` (status → schemat)."""
    kind = detect_format(definition)
    if kind == "wsdl":
        return wsdl_operations(definition)
    if kind == "asyncapi":
        return _asyncapi_operations(definition)
    return _openapi_operations(definition)
