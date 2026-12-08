"""Wspólne dla celów Kafka i Rabbit: korelacja, wynik publikacji, klasyfikacja błędów brokera."""

import json
import time
import uuid
from typing import Any

from app.core.errors import DomainError
from modules.connectors.transports import TargetResult
from modules.mapping import render

POLL_S = 0.05


def correlation_id(ctx: dict[str, Any] | None) -> str:
    return str((ctx or {}).get("correlation_id") or uuid.uuid4().hex)


def text(value: Any) -> str:
    if value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def rendered_headers(raw: dict[str, Any] | None, ctx: dict[str, Any]) -> dict[str, str]:
    return {str(k): text(render(v, ctx)) for k, v in (raw or {}).items()}


def elapsed_ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def from_domain_error(exc: DomainError, started: float, request: dict[str, Any]) -> TargetResult:
    """Błąd wbudowanego brokera: 503 (awaria kanału) = brak połączenia, reszta = odrzucenie."""
    outcome = "connection" if exc.status == 503 else "http_error"
    return TargetResult(
        outcome=outcome,
        status=exc.status,
        body=exc.to_body(),
        message=exc.message,
        duration_ms=elapsed_ms(started),
        request=request,
    )


def published(
    started: float, request: dict[str, Any], meta: dict[str, Any], cid: str
) -> TargetResult:
    """Publikacja bez czekania na odpowiedź (D37): 202 + identyfikator komunikatu."""
    return TargetResult(
        outcome="ok",
        status=202,
        body={**meta, "correlation_id": cid},
        duration_ms=elapsed_ms(started),
        request=request,
    )


def replied(
    started: float, request: dict[str, Any], payload: Any, headers: dict[str, Any]
) -> TargetResult:
    return TargetResult(
        outcome="ok",
        status=200,
        body=payload,
        headers={str(k): str(v) for k, v in (headers or {}).items()},
        duration_ms=elapsed_ms(started),
        request=request,
    )


def no_reply(started: float, request: dict[str, Any], where: str, timeout: float) -> TargetResult:
    return TargetResult(
        outcome="timeout",
        message=f"Brak odpowiedzi na {where} w {int(timeout * 1000)} ms.",
        duration_ms=elapsed_ms(started),
        request=request,
    )


def decode(raw: bytes | None) -> Any:
    if raw is None:
        return None
    text_value = raw.decode("utf-8", errors="replace")
    try:
        return json.loads(text_value)
    except ValueError:
        return text_value
