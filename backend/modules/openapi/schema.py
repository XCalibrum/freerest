"""JSON Schema z definicji API: rozwiązywanie `$ref`, spłaszczanie `allOf`, typy pól i przykłady.

Wspólne dla OpenAPI 2.0/3.0/3.1 i AsyncAPI — wszystkie trzymają schematy w JSON Schema."""

from typing import Any

from app.core.errors import DomainError

_SCALAR = {"string": "text", "integer": "number", "number": "number", "boolean": "boolean"}


class Resolver:
    """Lokalne referencje `#/...` w dokumencie (zewnętrzne pliki nie są obsługiwane)."""

    def __init__(self, doc: dict[str, Any]) -> None:
        self.doc = doc

    def ref(self, node: Any, depth: int = 0) -> Any:
        """Rozwiązuje łańcuch `$ref` węzła (z ochroną przed pętlą)."""
        while isinstance(node, dict) and "$ref" in node and depth < 32:
            target = str(node["$ref"])
            if not target.startswith("#/"):
                raise DomainError(
                    "openapi.external_ref",
                    f"Zewnętrzna referencja „{target}” — wklej definicję w jednym pliku (bundle).",
                )
            current: Any = self.doc
            for part in target[2:].split("/"):
                part = part.replace("~1", "/").replace("~0", "~")
                current = current.get(part) if isinstance(current, dict) else None
            node = current if current is not None else {}
            depth += 1
        return node

    def flat(self, schema: Any, depth: int = 0) -> dict[str, Any]:
        """Schemat bez `$ref` i z połączonym `allOf` (właściwości i wymagane pola)."""
        schema = self.ref(schema)
        if not isinstance(schema, dict):
            return {}
        if "allOf" not in schema or depth > 16:
            return schema
        merged: dict[str, Any] = {k: v for k, v in schema.items() if k != "allOf"}
        props: dict[str, Any] = dict(merged.get("properties") or {})
        required: list[str] = list(merged.get("required") or [])
        for part in schema["allOf"]:
            sub = self.flat(part, depth + 1)
            props.update(sub.get("properties") or {})
            required += [r for r in sub.get("required") or [] if r not in required]
            for key in ("type", "description", "example"):
                if key in sub and key not in merged:
                    merged[key] = sub[key]
        merged["properties"], merged["required"] = props, required
        merged.setdefault("type", "object")
        return merged


def inline(resolver: Resolver, schema: Any, depth: int = 0) -> Any:
    """Schemat bez żadnych `$ref` (samodzielny JSON Schema do walidacji payloadu tematu)."""
    node = resolver.ref(schema)
    if depth > 12:
        return {}
    if isinstance(node, dict):
        return {k: inline(resolver, v, depth + 1) for k, v in node.items() if k != "$ref"}
    if isinstance(node, list):
        return [inline(resolver, v, depth + 1) for v in node]
    return node


def ref_name(schema: Any) -> str:
    """Nazwa schematu z `$ref` (dla tablicy — nazwa elementu)."""
    if not isinstance(schema, dict):
        return ""
    if "$ref" in schema:
        return str(schema["$ref"]).rsplit("/", 1)[-1]
    if schema.get("type") == "array":
        return ref_name(schema.get("items"))
    return ""


def type_of(schema: dict[str, Any]) -> str:
    """Typ JSON Schema; w 3.1 `type` bywa listą (`["string", "null"]`)."""
    typ = schema.get("type")
    if isinstance(typ, list):
        typ = next((t for t in typ if t != "null"), "string")
    if not typ:
        typ = "object" if "properties" in schema else "string"
    return str(typ)


def to_field(name: str, schema: dict[str, Any], required: bool) -> dict[str, Any]:
    """Właściwość schematu → pole obiektu freerest (klucz = nazwa z kontraktu)."""
    typ = type_of(schema)
    field: dict[str, Any] = {"key": name, "label": schema.get("title", name), "required": required}
    if schema.get("enum"):
        field.update({"type": "choice", "options": [str(o) for o in schema["enum"]]})
    elif typ in ("object", "array"):
        field["type"] = "json"
    elif typ == "string" and schema.get("format") in ("date", "date-time"):
        field["type"] = "date" if schema.get("format") == "date" else "text"
    else:
        field["type"] = _SCALAR.get(typ, "text")
    return field


def fields_of(resolver: Resolver, schema: Any) -> list[dict[str, Any]]:
    flat = resolver.flat(schema)
    required = set(flat.get("required") or [])
    return [
        to_field(name, resolver.flat(prop), name in required)
        for name, prop in (flat.get("properties") or {}).items()
        if name != "id"  # identyfikator rekordu nadaje freerest
    ]


def sample(resolver: Resolver, schema: Any, depth: int = 0) -> Any:
    """Przykładowa wartość wg schematu: example → default → enum → typ."""
    flat = resolver.flat(schema)
    for key in ("example", "default"):
        if key in flat:
            return flat[key]
    if flat.get("examples") and isinstance(flat["examples"], list):
        return flat["examples"][0]
    if flat.get("enum"):
        return flat["enum"][0]
    typ = type_of(flat)
    if depth > 6:
        return None
    if typ == "object":
        return {
            k: sample(resolver, v, depth + 1) for k, v in (flat.get("properties") or {}).items()
        }
    if typ == "array":
        return [sample(resolver, flat.get("items") or {}, depth + 1)]
    if typ in ("integer", "number"):
        return 0
    if typ == "boolean":
        return True
    fmt = flat.get("format")
    return {"date": "2026-01-01", "date-time": "2026-01-01T00:00:00Z", "uuid": "{{uuid}}"}.get(
        str(fmt), "tekst"
    )
