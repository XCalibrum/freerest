"""Konwerter WSDL 1.1 (z XSD) na paczkę freerest: operacje portType → endpointy SOAP.

Odpowiedź budowana jest z komunikatu wyjściowego (document/literal wrapped albo rpc): pola,
które przyszły w żądaniu, wracają z żądania (`{{request.body.*}}`), pozostałe mają przykład wg typu XSD.
Obsługa: wiele `xsd:schema`, `element ref`, `complexContent/extension`, typy zagnieżdżone, listy
(`maxOccurs`), `soapAction` z bindingów SOAP 1.1 i 1.2."""

from typing import Any

from defusedxml import ElementTree as ET

from app.core.errors import DomainError
from app.core.text import slugify

_XSD_FIELD = {
    "string": "text",
    "int": "number",
    "integer": "number",
    "long": "number",
    "short": "number",
    "decimal": "number",
    "float": "number",
    "double": "number",
    "boolean": "boolean",
    "date": "date",
}
_XSD_SAMPLE: dict[str, Any] = {
    "int": 0,
    "integer": 0,
    "long": 0,
    "short": 0,
    "decimal": 0,
    "float": 0,
    "double": 0,
    "boolean": True,
    "date": "2026-01-01",
    "dateTime": "2026-01-01T00:00:00Z",
}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _qname(value: str) -> str:
    return value.rsplit(":", 1)[-1] if ":" in value else value


def _kids(node: Any, *names: str) -> list[Any]:
    return [c for c in node if _local(c.tag) in names]


class _Xsd:
    def __init__(self, root: Any) -> None:
        self.types: dict[str, Any] = {}
        self.elements: dict[str, Any] = {}
        for schema in (e for e in root.iter() if _local(e.tag) == "schema"):
            for child in schema:
                name = child.get("name", "")
                if name and _local(child.tag) in ("complexType", "simpleType"):
                    self.types[name] = child
                elif name and _local(child.tag) == "element":
                    self.elements[name] = child

    def shape(self, node: Any, depth: int = 0) -> dict[str, dict[str, Any]]:
        """Pola elementu/typu: nazwa → {xsd, many, required, shape (zagnieżdżone)}."""
        if node is None or depth > 8:
            return {}
        if _local(node.tag) == "element":
            inline = next(iter(_kids(node, "complexType")), None)
            if inline is not None:
                return self.shape(inline, depth + 1)
            return self.shape(self.types.get(_qname(node.get("type", ""))), depth + 1)
        out: dict[str, dict[str, Any]] = {}
        for ext in (e for e in node.iter() if _local(e.tag) == "extension"):
            out.update(self.shape(self.types.get(_qname(ext.get("base", ""))), depth + 1))
        for group in (e for e in node.iter() if _local(e.tag) in ("sequence", "all", "choice")):
            for el in _kids(group, "element"):
                ref = el.get("ref")
                target = self.elements.get(_qname(ref)) if ref else el
                name = _qname(ref) if ref else el.get("name", "")
                if target is None or not name or name in out:
                    continue
                xsd = _qname(target.get("type", "") or "")
                nested = (
                    self.shape(target, depth + 1) if xsd not in _XSD_SAMPLE | {"string": 1} else {}
                )
                out[name] = {
                    "xsd": xsd,
                    "many": el.get("maxOccurs") not in (None, "1"),
                    "required": el.get("minOccurs") != "0",
                    "shape": nested,
                }
        return out


def _field(name: str, info: dict[str, Any]) -> dict[str, Any]:
    typ = "json" if info["shape"] or info["many"] else _XSD_FIELD.get(info["xsd"], "text")
    return {"key": name, "label": name, "type": typ, "required": info["required"]}


def _sample(shape: dict[str, dict[str, Any]], echo: set[str], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, info in shape.items():
        path = f"{prefix}{name}"
        if info["shape"]:
            value: Any = _sample(info["shape"], echo, f"{path}.")
        elif path in echo:
            value = "{{request.body." + path + "}}"
        else:
            value = _XSD_SAMPLE.get(info["xsd"], name)
        out[name] = [value] if info["many"] else value
    return out


def _paths(shape: dict[str, dict[str, Any]], prefix: str = "") -> set[str]:
    out: set[str] = set()
    for name, info in shape.items():
        out.add(f"{prefix}{name}")
        out |= _paths(info["shape"], f"{prefix}{name}.")
    return out


def _read_messages(root: Any, xsd: _Xsd) -> tuple[dict[str, dict[str, dict[str, Any]]], set[str]]:
    """Komunikaty WSDL: nazwa → kształt pól (document/literal: pola elementu, rpc: części)."""
    messages: dict[str, dict[str, dict[str, Any]]] = {}
    wrappers: set[str] = set()
    for msg in (e for e in root if _local(e.tag) == "message"):
        shape: dict[str, dict[str, Any]] = {}
        for part in _kids(msg, "part"):
            if part.get("element"):  # document/literal: pola elementu
                wrappers.add(_qname(part.get("element", "")))
                shape.update(xsd.shape(xsd.elements.get(_qname(part.get("element", "")))))
            else:  # rpc: część = pole
                typ = _qname(part.get("type", ""))
                nested = xsd.shape(xsd.types.get(typ))
                shape[part.get("name", "")] = {
                    "xsd": typ,
                    "many": False,
                    "required": True,
                    "shape": nested,
                }
        messages[msg.get("name", "")] = shape
    return messages, wrappers


def convert_wsdl(definition: str, service_slug: str) -> dict[str, Any]:
    """WSDL → paczka: typy złożone jako obiekty, operacje jako endpointy SOAP z odpowiedzią."""
    try:
        root = ET.fromstring(definition.lstrip("﻿"))
    except ET.ParseError as exc:
        raise DomainError("openapi.bad_xml", f"To nie jest poprawny XML: {exc}") from exc
    if _local(root.tag) != "definitions":
        raise DomainError("openapi.bad_format", "To nie jest WSDL 1.1 (brak wsdl:definitions).")
    xsd = _Xsd(root)
    messages, wrappers = _read_messages(root, xsd)
    actions: dict[str, str] = {}
    for op in (e for b in root if _local(b.tag) == "binding" for e in _kids(b, "operation")):
        for sop in _kids(op, "operation"):
            actions.setdefault(op.get("name", ""), sop.get("soapAction", ""))
    service = next((e for e in root if _local(e.tag) == "service"), None)
    locations = [
        a.get("location", "")
        for a in (service.iter() if service is not None else [])
        if _local(a.tag) == "address"
    ]
    versions = sorted(
        {
            "1.2" if "soap12" in a.tag or "wsdl/soap12" in a.tag else "1.1"
            for a in (service.iter() if service is not None else [])
            if _local(a.tag) == "address"
        }
    )
    endpoints: list[dict[str, Any]] = []
    for port in (e for e in root if _local(e.tag) == "portType"):
        for op in _kids(port, "operation"):
            name = op.get("name", "")
            inp = next(iter(_kids(op, "input")), None)
            out = next(iter(_kids(op, "output")), None)
            req = messages.get(_qname(inp.get("message", "")) if inp is not None else "", {})
            resp = messages.get(_qname(out.get("message", "")) if out is not None else "", {})
            spec: dict[str, Any] = {
                "auth": {},
                "params": [
                    {"name": k, "in": "body", "required": v["required"]} for k, v in req.items()
                ],
                "success": {"status": 200, "body": _sample(resp, _paths(req)) or {"ok": True}},
            }
            if actions.get(name):
                spec["soap_action"] = actions[name]
            endpoints.append(
                {"service": service_slug, "method": "POST", "path": name, "spec": spec}
            )
    if service is None or not endpoints:
        raise DomainError("openapi.no_operations", "WSDL nie ma usługi albo operacji.")
    objects = []
    for type_name, node in [*xsd.types.items(), *xsd.elements.items()]:
        if type_name in wrappers or slugify(type_name) in {o["key"] for o in objects}:
            continue
        shape = xsd.shape(node)
        if shape:
            objects.append(
                {
                    "key": slugify(type_name),
                    "name": type_name,
                    "fields": [_field(k, v) for k, v in shape.items()],
                }
            )
    return {
        "system": {
            "slug": service_slug,
            "name": service.get("name", service_slug),
            "description": f"WSDL 1.1, SOAP {'/'.join(versions) or '1.1'}"
            + (f"; oryginalny adres: {locations[0]}" if locations else ""),
        },
        "objects": objects,
        "services": [{"slug": service_slug, "type": "soap"}],
        "endpoints": endpoints,
    }


_XSD_JSON = {
    "int": "integer",
    "integer": "integer",
    "long": "integer",
    "short": "integer",
    "decimal": "number",
    "float": "number",
    "double": "number",
    "boolean": "boolean",
}


def shape_schema(shape: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Kształt pól XSD → JSON Schema (pola wielokrotne jako tablice)."""
    props: dict[str, Any] = {}
    for name, info in shape.items():
        if info["shape"]:
            item: dict[str, Any] = shape_schema(info["shape"])
        else:
            item = {"type": _XSD_JSON.get(info["xsd"], "string")}
            if info["xsd"] in ("date", "dateTime"):
                item["format"] = "date" if info["xsd"] == "date" else "date-time"
        props[name] = {"type": "array", "items": item} if info["many"] else item
    required = [n for n, i in shape.items() if i["required"]]
    return {"type": "object", "properties": props, "required": required}


def wsdl_operations(definition: str) -> list[dict[str, Any]]:
    """Operacje WSDL: schemat żądania, odpowiedzi (200) i Fault (500) per operacja."""
    try:
        root = ET.fromstring(definition.lstrip("\ufeff"))
    except ET.ParseError as exc:
        raise DomainError("openapi.bad_xml", f"To nie jest poprawny XML: {exc}") from exc
    if _local(root.tag) != "definitions":
        raise DomainError("openapi.bad_format", "To nie jest WSDL 1.1 (brak wsdl:definitions).")
    xsd = _Xsd(root)
    messages, _ = _read_messages(root, xsd)
    fault = {
        "type": "object",
        "properties": {
            "faultcode": {"type": "string"},
            "faultstring": {"type": "string"},
            "detail": {"type": "object"},
        },
    }
    out: list[dict[str, Any]] = []
    for port in (e for e in root if _local(e.tag) == "portType"):
        for op in _kids(port, "operation"):
            name = op.get("name", "")
            inp = next(iter(_kids(op, "input")), None)
            res = next(iter(_kids(op, "output")), None)
            req = messages.get(_qname(inp.get("message", "")) if inp is not None else "", {})
            resp = messages.get(_qname(res.get("message", "")) if res is not None else "", {})
            responses: dict[str, Any] = {"200": shape_schema(resp)}
            for f in _kids(op, "fault"):
                detail = messages.get(_qname(f.get("message", "")), {})
                responses["500"] = {
                    **fault,
                    "properties": {**fault["properties"], "detail": shape_schema(detail)},
                }
            responses.setdefault("500", fault)
            out.append(
                {
                    "id": name,
                    "kind": "soap",
                    "method": "POST",
                    "path": name,
                    "summary": name,
                    "request": shape_schema(req),
                    "parameters": None,
                    "responses": responses,
                }
            )
    return out
