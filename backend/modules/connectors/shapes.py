"""Struktury pól operacji z przykładów JSON: źródła i cele mappingu dla połączenia (żądanie, odpowiedź, błąd).

Jedno miejsce dla edytora mappingu (``GET .../mapping``), ostrzeżeń pokrycia i maskowania."""

from typing import Any

from app.core.errors import DomainError
from modules.connectors.spec import operations, path_params
from modules.mapping import infer_schema

ERROR_BODY = {
    "type": "object",
    "properties": {
        "error": {
            "type": "object",
            "properties": {"code": {"type": "string"}, "message": {"type": "string"}},
        }
    },
}
_TEXT = {"type": "string"}


def body_schema(sample: Any) -> dict[str, Any] | None:
    return None if sample in (None, "", {}) else infer_schema(sample)


def _params(names: list[str], required: bool) -> dict[str, Any]:
    out: dict[str, Any] = {"type": "object", "properties": {n: dict(_TEXT) for n in names}}
    if required and names:
        out["required"] = list(names)
    return out


def request_schema(
    svc: dict[str, Any], op: dict[str, Any], required: bool = False
) -> dict[str, Any]:
    """`{body, path, query}` operacji. Dla celu C parametry ścieżki są wymagane."""
    props: dict[str, Any] = {}
    body = body_schema(op.get("request"))
    if body is not None:
        props["body"] = body
    if svc.get("kind") == "rest":
        path = path_params(str(op.get("path") or ""))
        if path:
            props["path"] = _params(path, required)
        if op.get("query"):
            props["query"] = _params(list(op["query"]), False)
    out: dict[str, Any] = {"type": "object", "properties": props}
    if required and "path" in props:
        out["required"] = ["path"]
    return out


def error_source(err: dict[str, Any] | None) -> dict[str, Any]:
    body = body_schema((err or {}).get("body")) or {"type": "object"}
    return {
        "type": "object",
        "properties": {
            "outcome": dict(_TEXT),
            "status": {"type": "integer"},
            "message": dict(_TEXT),
            "body": body,
            "fault": {
                "type": "object",
                "properties": {
                    "code": dict(_TEXT),
                    "string": dict(_TEXT),
                    "detail": {"type": "object"},
                },
            },
        },
    }


def route_parts(conn: Any, op_id: str) -> tuple[dict, dict, dict, dict, dict]:
    """(połączenie, usługa B, operacja B, usługa C, operacja C) dla operacji B."""
    route = next((r for r in conn.routes or [] if r.get("exposed_op") == op_id), None)
    if route is None:
        raise DomainError(
            "connectors.no_route", "Operacja nie jest połączona z systemem docelowym.", 404
        )
    ex_svc, ex_op = operations((conn.exposed or {}).get("services") or [])[op_id]
    tg_svc, tg_op = operations((conn.target or {}).get("services") or [])[route["target_op"]]
    return route, ex_svc, ex_op, tg_svc, tg_op


def mapping_plan(conn: Any, op_id: str, side: str, index: int = -1) -> dict[str, Any]:
    """Źródła (prefiks + schemat), schemat celu i reguły dla strony mappingu połączenia."""
    route, ex_svc, ex_op, tg_svc, tg_op = route_parts(conn, op_id)
    request = request_schema(ex_svc, ex_op)
    if side == "zadanie":
        return {
            "sources": [{"prefix": "request", "schema": request}],
            "target": request_schema(tg_svc, tg_op, required=True),
            "rules": route.get("request_mapping") or [],
        }
    if side == "odpowiedz":
        return {
            "sources": [
                {"prefix": "response.body", "schema": body_schema(tg_op.get("response"))},
                {"prefix": "request", "schema": request},
            ],
            "target": body_schema(ex_op.get("response")),
            "rules": route.get("response_mapping") or [],
        }
    errors = route.get("errors") or []
    if not 0 <= index < len(errors):
        raise DomainError("connectors.no_error_mapping", "Nie ma takiego mapowania błędu.", 404)
    entry = errors[index]
    src = next((e for e in tg_op.get("errors") or [] if e["id"] == entry["source"]), None)
    dst = next((e for e in ex_op.get("errors") or [] if e["id"] == entry.get("target")), None)
    return {
        "sources": [
            {"prefix": "error", "schema": error_source(src)},
            {"prefix": "request", "schema": request},
        ],
        "target": body_schema((dst or {}).get("body")) or ERROR_BODY,
        "rules": entry.get("mapping") or [],
    }
