"""Błędy C → błędy B (D36 w wersji z mapowaniem błędów).

Wynik C, który nie jest `ok`, dopasowujemy do błędu zdefiniowanego na operacji C (`status`: „404”, „4xx”,
„500-503”, lista po przecinku), a timeout i brak połączenia do błędów technicznych `timeout`/`connection`.
Połączenie mapuje źródło (id błędu C albo `timeout`/`connection`/`other`) na błąd B: status z błędu B,
ciało z reguł mappingu (kontekst `error.*`, `request.*`) albo przykład błędu B jako szablon.
Bez mapowania: odpowiedzi domyślne D36."""

import re
from dataclasses import dataclass, field
from typing import Any

from modules.connectors.transports import TargetResult
from modules.mapping import apply_mapping, render

DEFAULTS: dict[str, tuple[int, str, str]] = {
    "timeout": (504, "connector.timeout", "System docelowy nie odpowiedział w czasie."),
    "connection": (502, "connector.unreachable", "Brak połączenia z systemem docelowym."),
    "other": (502, "connector.upstream_error", "System docelowy zwrócił błąd."),
}
RETRYABLE = ("timeout", "connection")
_RANGE = re.compile(r"^(\d{3})-(\d{3})$")


@dataclass
class ErrorReply:
    status: int
    body: Any
    code: str
    headers: dict[str, str] = field(default_factory=dict)


def status_matches(spec: Any, status: int) -> bool:
    text = str(spec).strip().lower()
    if not text:
        return True
    if "," in text:
        return any(status_matches(part, status) for part in text.split(",") if part.strip())
    if text.endswith("xx") and len(text) == 3 and text[0].isdigit():
        return status // 100 == int(text[0])
    if m := _RANGE.match(text):
        return int(m.group(1)) <= status <= int(m.group(2))
    return text.isdigit() and status == int(text)


def classify(result: TargetResult, target_errors: list[dict[str, Any]]) -> list[str]:
    """Źródła błędu w kolejności dopasowania: błąd C z listy, techniczny, `other`."""
    out: list[str] = []
    if result.outcome in RETRYABLE:
        out.append(result.outcome)
    else:
        fault = str((result.fault or {}).get("code") or "")
        out += [
            e["id"]
            for e in target_errors
            if (e.get("status") or e.get("fault_code"))
            and (not e.get("status") or status_matches(e["status"], result.status))
            and (not e.get("fault_code") or e["fault_code"] == fault)
        ][:1]
    out.append("other")
    return out


def find_entry(route: dict[str, Any], sources: list[str]) -> tuple[str, dict[str, Any] | None]:
    by_source = {e.get("source"): e for e in route.get("errors") or []}
    for source in sources:
        if source in by_source:
            return source, by_source[source]
    return sources[0], None


def error_context(ctx: dict[str, Any], result: TargetResult) -> dict[str, Any]:
    return {
        **ctx,
        "error": {
            "outcome": result.outcome,
            "status": result.status,
            "body": result.body,
            "fault": result.fault or {},
            "message": result.message,
        },
    }


def respond(
    entry: dict[str, Any] | None,
    exposed_errors: list[dict[str, Any]],
    result: TargetResult,
    ctx: dict[str, Any],
) -> ErrorReply:
    """Odpowiedź dla A po błędzie C: zmapowany błąd B albo domyślna D36."""
    kind = result.outcome if result.outcome in RETRYABLE else "other"
    status, code, message = DEFAULTS[kind]
    target = next((e for e in exposed_errors if e["id"] == (entry or {}).get("target")), None)
    if target is not None:
        status = int(target.get("status") or status)
    ectx = error_context(ctx, result)
    if entry and entry.get("mapping"):
        return ErrorReply(status, apply_mapping(entry["mapping"], ectx), code)
    if target is not None and target.get("body") not in (None, "", {}):
        # bez reguł: przykład błędu B jest szablonem (`{{error.status}}`, `{{request.path.id}}`)
        return ErrorReply(status, render(target["body"], ectx), code)
    return ErrorReply(status, {"error": {"code": code, "message": message}}, code)
