"""Eksport kontraktu systemu: OpenAPI 3.0 dla usług REST i WSDL 1.1 dla usług SOAP.

Testowana aplikacja importuje stąd definicje usług tak, jakby pobierała je od prawdziwego dostawcy. Pola żądania
biorą się z deklarowanych parametrów (`spec.params`) i z odwołań `{{request.body.pole}}` w zachowaniu,
odpowiedzi i publikacji, a przykład odpowiedzi z szablonu sukcesu. Opis operacji: `spec.summary` (opcjonalny).
"""

import re
from typing import Any
from xml.sax.saxutils import escape, quoteattr

from app.core.errors import DomainError
from modules.systems.endpoints import list_endpoints
from modules.systems.service import get_system, list_services

_BODY_REF = re.compile(r"\{\{\s*request\.body\.([A-Za-z_][\w-]*)")
_PATH_PARAM = re.compile(r"\{([A-Za-z_]\w*)\}")
_NAME = re.compile(r"[^A-Za-z0-9_]")


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def body_fields(spec: dict[str, Any]) -> tuple[list[str], set[str]]:
    """Pola treści żądania (kolejność pierwszego wystąpienia) i te z nich, które są wymagane."""
    fields: list[str] = []
    required: set[str] = set()
    for p in spec.get("params") or []:
        if isinstance(p, dict) and p.get("in") == "body" and p.get("name"):
            name = str(p["name"]).split(".")[0]
            if name not in fields:
                fields.append(name)
            if p.get("required"):
                required.add(name)
    for text in _strings({k: v for k, v in spec.items() if k != "params"}):
        for name in _BODY_REF.findall(text):
            if name not in fields:
                fields.append(name)
    return fields, required


def _schema_of(example: Any) -> dict[str, Any]:
    if isinstance(example, dict):
        return {"type": "object", "properties": {k: _schema_of(v) for k, v in example.items()}}
    if isinstance(example, list):
        return {"type": "array", "items": _schema_of(example[0]) if example else {}}
    if isinstance(example, bool):
        return {"type": "boolean"}
    if isinstance(example, int | float):
        return {"type": "number"}
    return {"type": "string"}


def _op_id(method: str, path: str) -> str:
    words = [w for w in re.split(r"[^A-Za-z0-9]+", path) if w]
    return method.lower() + "".join(w[:1].upper() + w[1:] for w in words)


async def openapi_document(session: Any, system_ref: str, api_base: str) -> dict[str, Any]:
    """OpenAPI 3.0 wszystkich usług REST systemu (adres serwera = API freerest, ścieżki z prefiksem usługi)."""
    system = await get_system(session, system_ref)
    paths: dict[str, Any] = {}
    for service in await list_services(session, system.id):
        if service.type == "soap":
            continue
        for ep in await list_endpoints(session, service.id):
            spec = ep.spec_json or {}
            path = f"/mock/{system.slug}/{service.slug}{ep.path}"
            fields, required = body_fields(spec)
            params = [
                {"name": n, "in": "path", "required": True, "schema": {"type": "string"}}
                for n in _PATH_PARAM.findall(ep.path)
            ]
            params += [
                {
                    "name": str(p["name"]),
                    "in": str(p["in"]),
                    "required": bool(p.get("required")),
                    "schema": {"type": "string"},
                    **({"description": str(p["description"])} if p.get("description") else {}),
                }
                for p in spec.get("params") or []
                if isinstance(p, dict) and p.get("in") in ("query", "header") and p.get("name")
            ]
            auth = spec.get("auth") or {}
            if auth.get("header"):
                params.append(
                    {
                        "name": str(auth["header"]),
                        "in": "header",
                        "required": True,
                        "schema": {"type": "string"},
                    }
                )
            success = spec.get("success") or {}
            status = str(success.get("status", 200))
            example = success.get("body")
            operation: dict[str, Any] = {
                "operationId": _op_id(ep.method, f"{service.slug}{ep.path}"),
                "summary": str(spec.get("summary") or f"{ep.method} {ep.path}"),
                "tags": [service.slug],
                "parameters": params,
                "responses": {
                    status: {"description": "Sukces"}
                    if example is None
                    else {
                        "description": "Sukces",
                        "content": {
                            "application/json": {"schema": _schema_of(example), "example": example}
                        },
                    }
                },
            }
            if fields and ep.method.upper() not in ("GET", "DELETE", "HEAD"):
                body_schema: dict[str, Any] = {
                    "type": "object",
                    "properties": {f: {"type": "string"} for f in fields},
                }
                if required:
                    body_schema["required"] = [f for f in fields if f in required]
                operation["requestBody"] = {
                    "required": bool(required),
                    "content": {"application/json": {"schema": body_schema}},
                }
            paths.setdefault(path, {})[ep.method.lower()] = operation
    return {
        "openapi": "3.0.3",
        "info": {
            "title": system.name,
            "version": "1.0.0",
            "description": system.description or f"Usługi REST systemu {system.name} (freerest).",
        },
        "servers": [{"url": api_base}],
        "paths": paths,
    }


async def wsdl_document(session: Any, system_ref: str, service_slug: str, api_base: str) -> str:
    """WSDL 1.1 (document/literal wrapped, SOAP 1.1) jednej usługi SOAP: operacja = endpoint."""
    system = await get_system(session, system_ref)
    service = next(
        (
            s
            for s in await list_services(session, system.id)
            if s.slug == service_slug and s.type == "soap"
        ),
        None,
    )
    if service is None:
        raise DomainError("systems.not_found", "Nie ma takiej usługi SOAP.", status=404)
    ns = f"urn:freerest:{system.slug}:{service.slug}"
    name = _NAME.sub("_", service.slug)
    elements, messages, port_ops, binding_ops = [], [], [], []
    for ep in await list_endpoints(session, service.id):
        op = _NAME.sub("_", ep.path) or "Operacja"
        fields, required = body_fields(ep.spec_json or {})
        seq = "".join(
            f'<xs:element name="{_NAME.sub("_", f)}" type="xs:string"'
            f"{'' if f in required else ' minOccurs="0"'}/>"
            for f in fields
        )
        out = (ep.spec_json or {}).get("success", {}).get("body")
        out_seq = "".join(
            f'<xs:element name="{_NAME.sub("_", k)}" type="xs:string" minOccurs="0"/>'
            for k in (out if isinstance(out, dict) else {})
        )
        elements.append(
            f'<xs:element name="{op}"><xs:complexType><xs:sequence>{seq}'
            f"</xs:sequence></xs:complexType></xs:element>"
            f'<xs:element name="{op}Response"><xs:complexType><xs:sequence>{out_seq}'
            f"</xs:sequence></xs:complexType></xs:element>"
        )
        messages.append(
            f'<wsdl:message name="{op}Request"><wsdl:part name="parameters" element="tns:{op}"/>'
            f'</wsdl:message><wsdl:message name="{op}Response">'
            f'<wsdl:part name="parameters" element="tns:{op}Response"/></wsdl:message>'
        )
        summary = (ep.spec_json or {}).get("summary")
        doc = f"<wsdl:documentation>{escape(str(summary))}</wsdl:documentation>" if summary else ""
        port_ops.append(
            f'<wsdl:operation name="{op}">{doc}<wsdl:input message="tns:{op}Request"/>'
            f'<wsdl:output message="tns:{op}Response"/></wsdl:operation>'
        )
        binding_ops.append(
            f'<wsdl:operation name="{op}"><soap:operation soapAction="{op}" style="document"/>'
            '<wsdl:input><soap:body use="literal"/></wsdl:input>'
            '<wsdl:output><soap:body use="literal"/></wsdl:output></wsdl:operation>'
        )
    location = quoteattr(f"{api_base}/soap/{system.slug}/{service.slug}")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<wsdl:definitions name="{name}" targetNamespace="{ns}" xmlns:tns="{ns}"'
        ' xmlns:wsdl="http://schemas.xmlsoap.org/wsdl/"'
        ' xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/"'
        ' xmlns:xs="http://www.w3.org/2001/XMLSchema">'
        f'<wsdl:types><xs:schema targetNamespace="{ns}" elementFormDefault="qualified">'
        f"{''.join(elements)}</xs:schema></wsdl:types>"
        f"{''.join(messages)}"
        f'<wsdl:portType name="{name}PortType">{"".join(port_ops)}</wsdl:portType>'
        f'<wsdl:binding name="{name}Binding" type="tns:{name}PortType">'
        '<soap:binding transport="http://schemas.xmlsoap.org/soap/http" style="document"/>'
        f"{''.join(binding_ops)}</wsdl:binding>"
        f'<wsdl:service name="{name}"><wsdl:port name="{name}Port" binding="tns:{name}Binding">'
        f"<soap:address location={location}/></wsdl:port></wsdl:service>"
        "</wsdl:definitions>"
    )
