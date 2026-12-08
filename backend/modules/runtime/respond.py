"""Odpowiedzi dyspozytora: ciało błędu, błąd mocka (JSON albo SOAP Fault) i zapis w CallLog."""

import json
from typing import Any

from app.core.redaction import redact
from modules.runtime.interp import Ctx, render_template
from modules.soap import render_fault


def _error_body(code: str, message: str, issues: list[str] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"error": {"code": code, "message": message}}
    if issues:
        body["error"]["issues"] = issues
    return body


def _mock_error(is_soap: bool, code: str, message: str) -> Any:
    return render_fault(code, message) if is_soap else _error_body(code, message)


def render_error_text(text: str, status: int, code: str, message: str, issues: list[str]) -> Any:
    """Własne ciało błędu użytkownika (JSON albo tekst) z bindingami `{{error.status|code|message|issues}}`."""
    ctx = Ctx(
        values={"error": {"status": status, "code": code, "message": message, "issues": issues}}
    )
    try:
        template: Any = json.loads(text)
    except ValueError:
        template = text
    return render_template(template, ctx)


def _standard_error(body: Any) -> dict[str, Any] | None:
    """Treść `{"error": {...}}` zbudowana przez freerest (a nie własne ciało reguły)."""
    if isinstance(body, dict) and set(body) == {"error"} and isinstance(body["error"], dict):
        return body["error"]
    return None


def apply_error_template(service: Any, status: int, body: Any) -> Any:
    """Szablon błędów usługi REST: każda odpowiedź błędu w formacie systemu, który mock udaje."""
    template = str(getattr(service, "error_template", "") or "").strip()
    error = _standard_error(body)
    if not template or error is None or status < 400 or service.type == "soap":
        return body
    return render_error_text(
        template,
        status,
        str(error.get("code", "")),
        str(error.get("message", "")),
        [str(i) for i in error.get("issues", [])],
    )


async def _all_masked_keys(session: Any) -> set[str]:
    from sqlalchemy import select

    from modules.objects import ObjectDef

    keys: set[str] = set()
    for obj in await session.scalars(select(ObjectDef)):
        keys.update(f["key"] for f in obj.fields_json if f.get("masked"))
    return keys


async def _finish(
    session: Any, service: Any, method: str, path: str, status: int, body: Any, *, endpoint_id: str
) -> tuple[int, Any, str]:
    from modules.runtime.models import CallLog

    body = apply_error_template(service, status, body)
    masked = await _all_masked_keys(session)
    logged = redact(body, masked) if masked else body
    session.add(
        CallLog(
            service_id=service.id,
            method=method,
            path=path,
            status=status,
            response_json=logged if isinstance(logged, dict) else {"xml": str(logged)},
            latency_ms=0,
            endpoint_id=endpoint_id,
            owner_id="system",
        )
    )
    await session.commit()
    return status, body, "xml" if service.type == "soap" else "json"
