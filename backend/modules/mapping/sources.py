"""Źródła schematów dla drzew mappingu: definicja (OpenAPI/WSDL/AsyncAPI), endpoint freerest,
obiekt i próbka JSON/XML. Każde źródło zwraca ``schema`` i gotowe ``tree``."""

import json
import re
from typing import Any

from defusedxml import ElementTree as ET
from sqlalchemy import select

from app.core.errors import DomainError
from modules.mapping.schema import infer_schema, tree_dicts
from modules.objects import ObjectDef
from modules.openapi import operation_schemas
from modules.systems import EndpointDef

_BODY_REF = re.compile(r"\{\{\s*request\.body\.([a-zA-Z0-9_.\[\]-]+)\s*\}\}")
_FIELD_TYPES = {
    "number": {"type": "number"},
    "boolean": {"type": "boolean"},
    "date": {"type": "string", "format": "date"},
    "json": {"type": "object"},
    "reference": {"type": "string"},
}
ERROR_SCHEMA = {
    "type": "object",
    "properties": {
        "error": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "message": {"type": "string"},
                "issues": {"type": "array", "items": {"type": "string"}},
            },
        }
    },
}


def described(schema: dict[str, Any] | None) -> dict[str, Any]:
    return {"schema": schema, "tree": tree_dicts(schema)}


def list_operations(definition: str) -> list[dict[str, Any]]:
    return [
        {k: op[k] for k in ("id", "kind", "method", "path", "summary")}
        for op in operation_schemas(definition)
    ]


def from_definition(definition: str, operation: str) -> dict[str, Any]:
    ops = operation_schemas(definition)
    op = next((o for o in ops if o["id"] == operation), None)
    if op is None:
        if len(ops) == 1 and not operation:
            op = ops[0]
        else:
            raise DomainError(
                "mapping.unknown_operation", f"Definicja nie ma operacji „{operation}”.", 404
            )
    return {
        "operation": {k: op[k] for k in ("id", "kind", "method", "path", "summary")},
        "request": described(op["request"]),
        "parameters": described(op["parameters"]),
        "responses": {status: described(schema) for status, schema in op["responses"].items()},
    }


def _body_schema_from_spec(spec: dict[str, Any]) -> dict[str, Any] | None:
    """Pola ciała endpointu: parametry `in: body` i referencje `{{request.body.*}}` w konfiguracji."""
    props: dict[str, Any] = {}
    required: list[str] = []
    for p in spec.get("params") or []:
        if p.get("in", "body") == "body" and p.get("name"):
            props[str(p["name"])] = _FIELD_TYPES.get(str(p.get("type", "")), {"type": "string"})
            if p.get("required"):
                required.append(str(p["name"]))
    for name in _BODY_REF.findall(json.dumps(spec, ensure_ascii=False)):
        props.setdefault(name.split(".")[0].split("[")[0], {"type": "string"})
    if not props:
        return None
    return {"type": "object", "properties": props, "required": required}


def _template_schema(body: Any) -> dict[str, Any] | None:
    if body in (None, "", {}):
        return None
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except ValueError:
            return {"type": "string"}
    return infer_schema(body)


async def from_endpoint(session: Any, endpoint_id: str) -> dict[str, Any]:
    ep = await session.get(EndpointDef, endpoint_id)
    if ep is None:
        raise DomainError("mapping.unknown_endpoint", "Nie ma takiego endpointu.", 404)
    spec = ep.spec_json or {}
    success = spec.get("success") or {}
    responses: dict[str, Any] = {
        str(success.get("status", 200)): described(_template_schema(success.get("body")))
    }
    for neg in spec.get("negatives") or []:
        status = str(neg.get("status", 400))
        schema = _template_schema(neg.get("body")) or ERROR_SCHEMA
        responses.setdefault(status, described(schema))
    return {
        "operation": {
            "id": ep.id,
            "kind": "rest",
            "method": ep.method,
            "path": ep.path,
            "summary": str(spec.get("summary", "")),
        },
        "request": described(_body_schema_from_spec(spec)),
        "responses": responses,
    }


async def from_object(session: Any, key: str) -> dict[str, Any]:
    obj = await session.scalar(select(ObjectDef).where(ObjectDef.key == key))
    if obj is None:
        raise DomainError("mapping.unknown_object", f"Nie ma obiektu „{key}”.", 404)
    props: dict[str, Any] = {"id": {"type": "string"}}
    required: list[str] = []
    for f in obj.fields_json or []:
        if f.get("hidden"):
            continue
        field_schema = dict(_FIELD_TYPES.get(str(f.get("type", "")), {"type": "string"}))
        if f.get("options"):
            field_schema["enum"] = list(f["options"])
        if f.get("masked"):
            field_schema["x-masked"] = True
        props[str(f["key"])] = field_schema
        if f.get("required"):
            required.append(str(f["key"]))
    return described({"type": "object", "properties": props, "required": required})


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def xml_to_data(node: Any) -> Any:
    """Element XML → dane JSON: dzieci jako obiekt, powtórzone nazwy jako tablica, liście jako tekst."""
    children = list(node)
    if not children:
        return (node.text or "").strip()
    out: dict[str, Any] = {}
    for child in children:
        name, value = _local(child.tag), xml_to_data(child)
        if name in out:
            out[name] = out[name] if isinstance(out[name], list) else [out[name]]
            out[name].append(value)
        else:
            out[name] = value
    return out


def parse_sample(text: str) -> Any:
    """JSON albo XML (koperta SOAP: pierwszy element ciała)."""
    text = text.lstrip("﻿").strip()
    if text.startswith("<"):
        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            raise DomainError("mapping.bad_sample", f"To nie jest poprawny XML: {exc}") from exc
        if _local(root.tag) == "Envelope":
            body = next((c for c in root if _local(c.tag) == "Body"), None)
            first = next(iter(body), None) if body is not None else None
            if first is None:
                raise DomainError("mapping.bad_sample", "Koperta SOAP nie ma treści w Body.")
            data = xml_to_data(first)
            return data if isinstance(data, dict) else {_local(first.tag): data}
        return xml_to_data(root)
    try:
        return json.loads(text)
    except ValueError as exc:
        raise DomainError(
            "mapping.bad_sample", f"Próbka nie jest poprawnym JSON ani XML: {exc}"
        ) from exc


def from_sample(text: str) -> dict[str, Any]:
    return described(infer_schema(parse_sample(text)))
