"""Transporty do systemu docelowego C (D32): port ``TargetTransport`` i wynik ``TargetResult`` (D36)."""

from dataclasses import dataclass, field
from typing import Any, Protocol

from modules.credentials import ResolvedCredential

#: rodzaje wyniku C (D36)
OUTCOMES = ("ok", "http_error", "soap_fault", "timeout", "connection", "invalid_response")
SECRET_HEADERS = {"authorization", "proxy-authorization", "x-api-key", "cookie"}


@dataclass
class TargetResult:
    outcome: str
    status: int = 0
    headers: dict[str, str] = field(default_factory=dict)
    body: Any = None
    raw: str = ""
    fault: dict[str, Any] | None = None
    duration_ms: int = 0
    message: str = ""
    request: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "outcome": self.outcome,
            "status": self.status,
            "headers": self.headers,
            "body": self.body,
            "raw": self.raw[:20_000],
            "fault": self.fault,
            "duration_ms": self.duration_ms,
            "message": self.message,
            "request": self.request,
        }


class TargetTransport(Protocol):
    async def call(
        self,
        target: dict[str, Any],
        payload: Any,
        cred: ResolvedCredential | None,
        timeout: float,
        ctx: dict[str, Any] | None = None,
    ) -> TargetResult: ...


def hide_headers(headers: dict[str, str], cred: ResolvedCredential | None = None) -> dict[str, str]:
    """Nagłówki do kroków przebiegu: wartości uwierzytelniające zakryte."""
    secret = set(SECRET_HEADERS)
    if cred is not None and cred.kind == "api_key":
        secret.add(str(cred.meta.get("name", "X-API-Key")).lower())
    return {k: ("***" if k.lower() in secret else v) for k, v in headers.items()}


def hide_params(params: dict[str, Any], cred: ResolvedCredential | None = None) -> dict[str, Any]:
    if cred is not None and cred.kind == "api_key" and cred.meta.get("location") == "query":
        name = str(cred.meta.get("name", ""))
        return {k: ("***" if k == name else v) for k, v in params.items()}
    return params


def get_transport(kind: str) -> TargetTransport:
    from modules.connectors.transports.registry import TRANSPORTS

    return TRANSPORTS[kind]
