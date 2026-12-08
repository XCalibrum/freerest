"""Konwerter OpenAPI 3.0/3.1/3.2 i Swagger 2.0 (JSON albo YAML) na paczkę freerest.

Kontrakt zostaje taki, jak w definicji: nazwy pól, kody statusu, tablica na liście, 204 bez ciała.
Operacje CRUD na zasobie (kolekcja + `/{id}`) dostają stan w obiektach, pozostałe — przykład z definicji."""

from typing import Any

import yaml

from app.core.errors import DomainError
from app.core.text import slugify
from modules.openapi.schema import Resolver, fields_of, ref_name, sample, type_of

# „query” to nowa metoda HTTP z OpenAPI 3.2 (bezpieczne żądanie z ciałem), reszta to standard
METHODS = ("get", "post", "put", "patch", "delete", "head", "options", "query")


def _load_any(definition: str) -> dict[str, Any]:
    """JSON albo YAML (JSON jest podzbiorem YAML), z tolerancją na BOM."""
    try:
        doc = yaml.safe_load(definition.lstrip("﻿")) or {}
    except yaml.YAMLError as exc:
        raise DomainError(
            "openapi.bad_format", f"To nie jest poprawny JSON ani YAML: {exc}"
        ) from exc
    if not isinstance(doc, dict):
        raise DomainError("openapi.bad_format", "Definicja musi być obiektem JSON/YAML.")
    return doc


def _load(definition: str) -> dict[str, Any]:
    doc = _load_any(definition)
    if not ("openapi" in doc or "swagger" in doc or "paths" in doc):
        raise DomainError("openapi.bad_format", "Definicja nie jest dokumentem OpenAPI/Swagger.")
    return doc


class _Api:
    def __init__(self, doc: dict[str, Any]) -> None:
        self.doc = doc
        self.v2 = str(doc.get("swagger", "")).startswith("2")
        self.r = Resolver(doc)
        named = doc.get("definitions") if self.v2 else (doc.get("components") or {}).get("schemas")
        self.named: dict[str, Any] = named or {}
        self.objects: dict[str, dict[str, Any]] = {}

    def body_schema(self, op: dict[str, Any], params: list[dict[str, Any]]) -> Any:
        if self.v2:
            return next((p.get("schema") for p in params if p.get("in") == "body"), None)
        body = self.r.ref(op.get("requestBody") or {})
        return _json_content(body.get("content") or {}).get("schema")

    def response(self, op: dict[str, Any]) -> tuple[int, Any, Any]:
        """Pierwsza odpowiedź 2xx: (status, schemat, przykład)."""
        codes = sorted(str(c) for c in (op.get("responses") or {}) if str(c).startswith("2"))
        if not codes:
            return 200, None, None
        responses = op["responses"]
        resp = self.r.ref(responses.get(codes[0], responses.get(int(codes[0]), {})))
        status = int(codes[0]) if codes[0].isdigit() else 200
        if self.v2:
            example = (resp.get("examples") or {}).get("application/json")
            return status, resp.get("schema"), example
        media = _json_content(resp.get("content") or {})
        example = media.get("example")
        if example is None and media.get("examples"):
            first = next(iter(media["examples"].values()))
            example = self.r.ref(first).get("value")
        return status, media.get("schema"), example

    def resource(self, name: str, schema: Any) -> str:
        """Obiekt dla zasobu: ze schematu nazwanego albo zbudowany ze schematu inline."""
        key = slugify(name)
        if key and key not in self.objects:
            fields = fields_of(self.r, schema)
            if not fields:
                return ""
            self.objects[key] = {"key": key, "name": name, "fields": fields}
        return key if key in self.objects else ""


def _json_content(content: dict[str, Any]) -> dict[str, Any]:
    for mime, media in content.items():
        if "json" in mime:
            return media or {}
    return next(iter(content.values()), {}) or {}


def _params(api: _Api, item: dict[str, Any], op: dict[str, Any]) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for raw in [*(item.get("parameters") or []), *(op.get("parameters") or [])]:
        p = api.r.ref(raw)
        merged[(str(p.get("name")), str(p.get("in")))] = p
    return list(merged.values())


def _collection(path: str) -> str:
    segs = path.rstrip("/").split("/")
    return "/".join(segs[:-1]) if segs and segs[-1].startswith("{") else path


def _resource_names(api: _Api, paths: dict[str, Any]) -> dict[str, tuple[str, Any]]:
    """Kolekcja → (nazwa zasobu, schemat) z pierwszej operacji, która wskazuje schemat."""
    found: dict[str, tuple[str, Any]] = {}
    for path, raw_item in paths.items():
        item = api.r.ref(raw_item)
        for method in METHODS:
            if method not in item:
                continue
            op = item[method] or {}
            params = _params(api, item, op)
            _, resp, _ = api.response(op)
            for schema in (api.body_schema(op, params), resp):
                name = ref_name(schema)
                if name and type_of(api.r.flat(api.named.get(name, {}))) == "object":
                    found.setdefault(_collection(path), (name, api.named[name]))
    return found


def _endpoint(api: _Api, path: str, method: str, item: dict, op: dict, resources: dict) -> dict:
    params = _params(api, item, op)
    body = api.body_schema(op, params)
    status, resp, example = api.response(op)
    path_params = [p for p in params if p.get("in") == "path"]
    is_item = path.rstrip("/").split("/")[-1].startswith("{")
    coll = _collection(path)
    name, schema = resources.get(coll, ("", None))
    if not name and method == "post" and not is_item and body is not None:
        name, schema = coll.rsplit("/", 1)[-1] or "zasob", body  # zasób ze schematu inline
    obj = api.resource(name, schema) if name else ""
    spec: dict[str, Any] = {
        "params": [
            {"name": p.get("name"), "in": p.get("in"), "required": bool(p.get("required"))}
            for p in params
            if p.get("in") in ("query", "header", "path")
        ]
    }
    no_body = status == 204 or (resp is None and example is None)
    record_body: Any = None if no_body else "{{record}}"
    id_ref = (
        "{{request.path." + str(path_params[-1].get("name", "id")) + "}}" if path_params else ""
    )
    if obj and method == "post" and not is_item:
        fields = api.objects[obj]["fields"]
        spec["behavior"] = {
            "kind": "create",
            "object": obj,
            "skip_missing": True,
            "map": {f["key"]: "{{request.body." + f["key"] + "}}" for f in fields},
        }
        spec["params"] += [
            {"name": f["key"], "in": "body", "required": True} for f in fields if f["required"]
        ]
        # odpowiedź to sam zasób → rekord; inna treść (np. 202 {"ticket": …}) → przykład z definicji
        same = ref_name(resp) in ("", name) and example is None
        spec["success"] = {
            "status": status,
            "body": "{{record}}"
            if same
            else (example if example is not None else sample(api.r, resp)),
        }
    elif obj and method == "get" and not is_item:
        flat = api.r.flat(resp)
        if type_of(flat) == "object":  # np. {"items": [...], "total": 3}
            props = (flat.get("properties") or {}).items()
            arr = next((k for k, v in props if type_of(api.r.flat(v)) == "array"), "items")
            body_tpl: Any = {**(sample(api.r, flat) or {}), arr: "{{record}}"}
        else:
            body_tpl = "{{record}}"
        spec["behavior"] = {"kind": "list", "object": obj}
        spec["success"] = {"status": status, "body": body_tpl}
    elif obj and is_item and method in ("get", "put", "patch", "delete"):
        kind = {"get": "get", "put": "update", "patch": "update", "delete": "delete"}[method]
        spec["behavior"] = {"kind": kind, "object": obj, "id": id_ref}
        spec["success"] = {"status": status, "body": "{{record}}" if kind == "get" else record_body}
    else:
        spec["success"] = {
            "status": status,
            "body": example
            if example is not None
            else (sample(api.r, resp) if resp is not None else None),
        }
    return {"method": method.upper(), "path": path, "spec": spec}


def convert(definition: str, service_slug: str) -> dict[str, Any]:
    """Dokument OpenAPI/Swagger → paczka: obiekty ze schematów, endpointy z zachowaniem."""
    doc = _load(definition)
    api = _Api(doc)
    paths = doc.get("paths") or {}
    resources = _resource_names(api, paths)
    endpoints = []
    for path, raw_item in paths.items():
        item = api.r.ref(raw_item) or {}
        for method in METHODS:
            if method in item:
                ep = _endpoint(api, path, method, item, item[method] or {}, resources)
                endpoints.append({"service": service_slug, **ep})
    if not endpoints:
        raise DomainError("openapi.no_paths", "Definicja nie ma żadnej ścieżki z operacją.")
    for name, schema in api.named.items():  # pozostałe nazwane obiekty też jako typy danych
        if type_of(api.r.flat(schema)) == "object":
            api.resource(name, schema)
    info = doc.get("info") or {}
    if api.v2:
        scheme = (doc.get("schemes") or ["https"])[0]
        origin = f"{scheme}://{doc.get('host', '')}{doc.get('basePath', '')}"
    else:
        origin = ((doc.get("servers") or [{}])[0] or {}).get("url", "")
    kind = f"Swagger {doc.get('swagger')}" if api.v2 else f"OpenAPI {doc.get('openapi', '3')}"
    return {
        "system": {
            "slug": service_slug,
            "name": str(info.get("title") or service_slug),
            "description": f"{kind}, wersja {info.get('version', '?')}"
            + (f"; oryginalny adres: {origin}" if origin.strip(":/") else ""),
        },
        "objects": list(api.objects.values()),
        "services": [{"slug": service_slug, "type": "rest"}],
        "endpoints": endpoints,
    }
