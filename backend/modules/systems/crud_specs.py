"""Specyfikacje wygenerowanych mocków CRUD (REST i SOAP) oraz nazwy zasobów pary (obiekt, system)."""

from typing import Any

from modules.objects import ObjectDef, Relation


def rest_slug(key: str) -> str:
    return f"{key}-rest"


def soap_slug(key: str) -> str:
    return f"{key}-soap"


def topic_slug(key: str, system_slug: str) -> str:
    return f"{key}-{system_slug}-topic"


def queue_slug(key: str, system_slug: str) -> str:
    return f"{key}-{system_slug}-queue"


def exchange_name(key: str, system_slug: str) -> str:
    return f"{key}-{system_slug}-exchange"


def _active_fields(obj: ObjectDef) -> list[dict[str, Any]]:
    return [f for f in obj.fields_json if not f.get("hidden")]


def _publish_expand(obj: ObjectDef, rels: list[Relation]) -> dict[str, Any]:
    """`publish.expand` z ustawienia obiektu; ścieżki relacji, których już nie ma, pomijamy."""
    names = {r.name for r in rels}
    paths = [p for p in obj.publish_expand or [] if p.split(".")[0] in names]
    return {"expand": paths} if paths else {}


def _expand_param(rels: list[Relation], src: str) -> dict[str, Any]:
    names = ", ".join(r.name for r in rels)
    return {
        "name": "expand",
        "in": src,
        "required": False,
        "description": f"Relacje do rozwinięcia, po przecinku (zagnieżdżenia kropką): {names}",
    }


def _rest_relation_specs(key: str, rels: list[Relation]) -> list[tuple[str, str, dict[str, Any]]]:
    """`GET /{key}/{id}/{relacja}`: rekord wskazywany (do przodu) albo lista wskazujących (wstecz)."""
    out: list[tuple[str, str, dict[str, Any]]] = []
    for rel in rels:
        body: Any = "{{record}}" if rel.kind == "one" else {"items": "{{record}}"}
        out.append(
            (
                "GET",
                f"/{key}/{{id}}/{rel.name}",
                {
                    "auth": {},
                    "summary": f"{rel.target} powiązane z {key} ({rel.name})",
                    "params": [{"name": "expand", "in": "query", "required": False}],
                    "behavior": {
                        "kind": "related",
                        "object": key,
                        "id": "{{request.path.id}}",
                        "relation": rel.name,
                        "expand_from_request": True,
                    },
                    "success": {"status": 200, "body": body},
                },
            )
        )
    return out


def _soap_relation_specs(key: str, rels: list[Relation]) -> list[tuple[str, str, dict[str, Any]]]:
    """`get_{key}_{relacja}` (do przodu) i `list_{key}_{relacja}` (wstecz)."""
    out: list[tuple[str, str, dict[str, Any]]] = []
    for rel in rels:
        op = f"{'get' if rel.kind == 'one' else 'list'}_{key}_{rel.name}"
        body: Any = "{{record}}" if rel.kind == "one" else {"items": "{{record}}"}
        out.append(
            (
                "POST",
                op,
                {
                    "auth": {},
                    "summary": f"{rel.target} powiązane z {key} ({rel.name})",
                    "params": [
                        {"name": "id", "in": "body", "required": True},
                        {"name": "expand", "in": "body", "required": False},
                    ],
                    "behavior": {
                        "kind": "related",
                        "object": key,
                        "id": "{{request.body.id}}",
                        "relation": rel.name,
                        "expand_from_request": True,
                    },
                    "success": {"status": 200, "body": body},
                },
            )
        )
    return out


def _rest_specs(
    obj: ObjectDef, t_slug: str, q_slug: str, rels: list[Relation] | None = None
) -> list[tuple[str, str, dict[str, Any]]]:
    key = obj.key
    rels = rels or []
    read_params = [_expand_param(rels, "query")] if rels else []
    pexp = _publish_expand(obj, rels)
    fields = _active_fields(obj)
    create_params = [
        {"name": f["key"], "in": "body", "required": bool(f.get("required"))} for f in fields
    ]
    update_params = [{"name": f["key"], "in": "body", "required": False} for f in fields]
    field_map = {f["key"]: f"{{{{request.body.{f['key']}}}}}" for f in fields}
    return [
        (
            "GET",
            f"/{key}",
            {
                "auth": {},
                "params": read_params,
                "behavior": {"kind": "list", "object": key, "expand_from_request": bool(rels)},
                "success": {"status": 200, "body": {"items": "{{record}}"}},
            },
        ),
        (
            "POST",
            f"/{key}",
            {
                "auth": {},
                "params": create_params,
                "behavior": {
                    "kind": "create",
                    "object": key,
                    "skip_missing": True,
                    "map": field_map,
                },
                "success": {"status": 201, "body": "{{record}}"},
                "publish": {
                    "topic": t_slug,
                    "queue": q_slug,
                    **pexp,
                    "payload": {"event": f"{key}.created", "object": key, "record": "{{record}}"},
                },
            },
        ),
        (
            "GET",
            f"/{key}/{{id}}",
            {
                "auth": {},
                "params": read_params,
                "behavior": {
                    "kind": "get",
                    "object": key,
                    "id": "{{request.path.id}}",
                    "expand_from_request": bool(rels),
                },
                "success": {"status": 200, "body": "{{record}}"},
            },
        ),
        (
            "PUT",
            f"/{key}/{{id}}",
            {
                "auth": {},
                "params": update_params,
                "behavior": {"kind": "update", "object": key, "id": "{{request.path.id}}"},
                "success": {"status": 200, "body": "{{record}}"},
                "publish": {
                    "topic": t_slug,
                    "queue": q_slug,
                    **pexp,
                    "payload": {"event": f"{key}.updated", "object": key, "record": "{{record}}"},
                },
            },
        ),
        (
            "DELETE",
            f"/{key}/{{id}}",
            {
                "auth": {},
                "behavior": {"kind": "delete", "object": key, "id": "{{request.path.id}}"},
                "success": {"status": 200, "body": {"ok": True, "id": "{{record.id}}"}},
                "publish": {
                    "topic": t_slug,
                    "queue": q_slug,
                    **pexp,
                    "payload": {"event": f"{key}.deleted", "object": key, "id": "{{record.id}}"},
                },
            },
        ),
        *_rest_relation_specs(key, rels),
    ]


def _soap_specs(
    obj: ObjectDef, t_slug: str, q_slug: str, rels: list[Relation] | None = None
) -> list[tuple[str, str, dict[str, Any]]]:
    key = obj.key
    rels = rels or []
    read_params = [_expand_param(rels, "body")] if rels else []
    pexp = _publish_expand(obj, rels)
    fields = _active_fields(obj)
    id_param = {"name": "id", "in": "body", "required": True}
    create_params = [
        {"name": f["key"], "in": "body", "required": bool(f.get("required"))} for f in fields
    ]
    update_params = [
        id_param,
        *[{"name": f["key"], "in": "body", "required": False} for f in fields],
    ]
    field_map = {f["key"]: f"{{{{request.body.{f['key']}}}}}" for f in fields}
    return [
        (
            "POST",
            f"list_{key}",
            {
                "auth": {},
                "params": read_params,
                "behavior": {
                    "kind": "list",
                    "object": key,
                    "filter_from_body": True,
                    "expand_from_request": bool(rels),
                },
                "success": {"status": 200, "body": {"items": "{{record}}"}},
            },
        ),
        (
            "POST",
            f"create_{key}",
            {
                "auth": {},
                "params": create_params,
                "behavior": {
                    "kind": "create",
                    "object": key,
                    "skip_missing": True,
                    "map": field_map,
                },
                "success": {"status": 201, "body": "{{record}}"},
                "publish": {
                    "topic": t_slug,
                    "queue": q_slug,
                    **pexp,
                    "payload": {"event": f"{key}.created", "object": key, "record": "{{record}}"},
                },
            },
        ),
        (
            "POST",
            f"get_{key}",
            {
                "auth": {},
                "params": [id_param, *read_params],
                "behavior": {
                    "kind": "get",
                    "object": key,
                    "id": "{{request.body.id}}",
                    "expand_from_request": bool(rels),
                },
                "success": {"status": 200, "body": "{{record}}"},
            },
        ),
        (
            "POST",
            f"update_{key}",
            {
                "auth": {},
                "params": update_params,
                "behavior": {
                    "kind": "update",
                    "object": key,
                    "id": "{{request.body.id}}",
                    "exclude_keys": ["id"],
                },
                "success": {"status": 200, "body": "{{record}}"},
                "publish": {
                    "topic": t_slug,
                    "queue": q_slug,
                    **pexp,
                    "payload": {"event": f"{key}.updated", "object": key, "record": "{{record}}"},
                },
            },
        ),
        (
            "POST",
            f"delete_{key}",
            {
                "auth": {},
                "params": [id_param],
                "behavior": {"kind": "delete", "object": key, "id": "{{request.body.id}}"},
                "success": {"status": 200, "body": {"ok": True, "id": "{{record.id}}"}},
                "publish": {
                    "topic": t_slug,
                    "queue": q_slug,
                    **pexp,
                    "payload": {"event": f"{key}.deleted", "object": key, "id": "{{record.id}}"},
                },
            },
        ),
        *_soap_relation_specs(key, rels),
    ]
