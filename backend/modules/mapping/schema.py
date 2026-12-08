"""Drzewo schematu do edytora mappingu: JSON Schema (z ``$ref``, ``allOf``, ``oneOf``, ``items``)
albo schemat wywnioskowany z próbki."""

from dataclasses import dataclass, field
from typing import Any

MAX_DEPTH = 12


@dataclass
class Node:
    path: str
    name: str
    type: str
    required: bool = False
    is_array: bool = False
    children: list["Node"] = field(default_factory=list)
    variant: bool = False  # oneOf/anyOf: pokazana pierwsza gałąź
    masked: bool = False  # format: password albo x-masked
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "name": self.name,
            "type": self.type,
            "required": self.required,
            "is_array": self.is_array,
            "variant": self.variant,
            "masked": self.masked,
            "description": self.description,
            "children": [c.to_dict() for c in self.children],
        }


def _deref(schema: Any, root: dict[str, Any], seen: frozenset[str]) -> tuple[dict, frozenset[str]]:
    """Rozwija ``$ref`` (``#/definitions/X``, ``#/$defs/X``, ``#/components/schemas/X``)."""
    while isinstance(schema, dict) and isinstance(schema.get("$ref"), str):
        ref = schema["$ref"]
        if ref in seen or not ref.startswith("#/"):
            return {"type": "object", "description": f"cykl {ref}"}, seen
        seen = seen | {ref}
        target: Any = root
        for part in ref[2:].split("/"):
            target = (
                target.get(part.replace("~1", "/").replace("~0", "~"), {})
                if isinstance(target, dict)
                else {}
            )
        schema = {**target, **{k: v for k, v in schema.items() if k != "$ref"}}
    return (schema if isinstance(schema, dict) else {}), seen


def _flatten(schema: dict, root: dict, seen: frozenset[str]) -> tuple[dict, bool, frozenset[str]]:
    """``allOf`` scala właściwości, ``oneOf``/``anyOf`` bierze pierwszą gałąź (flaga ``variant``)."""
    schema, seen = _deref(schema, root, seen)
    variant = False
    for key in ("oneOf", "anyOf"):
        options = schema.get(key)
        if isinstance(options, list) and options:
            first, seen = _deref(options[0], root, seen)
            rest = {k: v for k, v in schema.items() if k != key}
            schema = {**first, **rest}
            variant = True
    if isinstance(schema.get("allOf"), list):
        props: dict[str, Any] = dict(schema.get("properties") or {})
        required: list[str] = list(schema.get("required") or [])
        merged = {k: v for k, v in schema.items() if k != "allOf"}
        for part in schema["allOf"]:
            part, part_variant, seen = _flatten(part, root, seen)
            variant = variant or part_variant
            props.update(part.get("properties") or {})
            required += list(part.get("required") or [])
            for k, v in part.items():
                merged.setdefault(k, v)
        merged["properties"] = props
        merged["required"] = required
        merged.setdefault("type", "object")
        schema = merged
    return schema, variant, seen


def _type_of(schema: dict) -> str:
    t = schema.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), "string")
    if not t:
        if "properties" in schema:
            return "object"
        if "items" in schema:
            return "array"
        return "any"
    return str(t)


def _node(
    name: str, path: str, schema: Any, root: dict, required: bool, seen: frozenset[str], depth: int
) -> Node:
    schema, variant, seen = _flatten(schema if isinstance(schema, dict) else {}, root, seen)
    kind = _type_of(schema)
    node = Node(
        path=path,
        name=name,
        type=kind,
        required=required,
        variant=variant,
        masked=schema.get("format") == "password" or bool(schema.get("x-masked")),
        description=str(schema.get("description") or ""),
    )
    if depth >= MAX_DEPTH:
        return node
    if kind == "array":
        node.is_array = True
        items, item_variant, seen = _flatten(schema.get("items") or {}, root, seen)
        node.variant = node.variant or item_variant
        item_type = _type_of(items)
        node.type = f"array<{item_type}>"
        if item_type == "object":
            node.children = _children(items, f"{path}[]", root, seen, depth + 1)
    elif kind == "object":
        node.children = _children(schema, path, root, seen, depth + 1)
    return node


def _children(
    schema: dict, prefix: str, root: dict, seen: frozenset[str], depth: int
) -> list[Node]:
    required = set(schema.get("required") or [])
    props = schema.get("properties") or {}
    return [
        _node(
            name, f"{prefix}.{name}" if prefix else name, sub, root, name in required, seen, depth
        )
        for name, sub in props.items()
    ]


def schema_tree(schema: dict[str, Any] | None, root: dict[str, Any] | None = None) -> list[Node]:
    """Pola najwyższego poziomu schematu (z dziećmi). Tablica na szczycie daje węzeł ``[]``."""
    if not schema:
        return []
    root = root or schema
    flat, _, seen = _flatten(schema, root, frozenset())
    kind = _type_of(flat)
    if kind == "array":
        return [_node("[]", "[]", flat, root, True, seen, 0)]
    if kind != "object":
        return [_node("value", "value", flat, root, True, seen, 0)]
    return _children(flat, "", root, seen, 0)


def tree_dicts(schema: dict[str, Any] | None, root: dict[str, Any] | None = None) -> list[dict]:
    return [n.to_dict() for n in schema_tree(schema, root)]


def walk(nodes: list[Node]) -> list[Node]:
    out: list[Node] = []
    for n in nodes:
        out.append(n)
        out += walk(n.children)
    return out


def _merge(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    if a.get("type") == "object" and b.get("type") == "object":
        props = dict(a.get("properties") or {})
        for k, v in (b.get("properties") or {}).items():
            props[k] = _merge(props[k], v) if k in props else v
        return {"type": "object", "properties": props}
    return a


def infer_schema(sample: Any) -> dict[str, Any]:
    """JSON Schema z przykładowej wartości (pola obiektów bez wymagalności)."""
    if isinstance(sample, dict):
        return {"type": "object", "properties": {k: infer_schema(v) for k, v in sample.items()}}
    if isinstance(sample, list):
        items: dict[str, Any] = {}
        for item in sample:
            inferred = infer_schema(item)
            items = _merge(items, inferred) if items else inferred
        return {"type": "array", "items": items or {"type": "string"}}
    if isinstance(sample, bool):
        return {"type": "boolean"}
    if isinstance(sample, int):
        return {"type": "integer"}
    if isinstance(sample, float):
        return {"type": "number"}
    if sample is None:
        return {"type": "null"}
    return {"type": "string"}
