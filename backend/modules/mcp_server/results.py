"""Kto woła narzędzie i co z tego wyszło (niezależnie od SDK)."""

import json
from dataclasses import dataclass, field
from typing import Any

# nagłówki transportu MCP i HTTP: reszta idzie do mocka i łącznika (auth, bindingi `request.header`)
_TRANSPORT = {"host", "content-length", "content-type", "accept", "accept-encoding", "connection"}


@dataclass(frozen=True)
class Caller:
    headers: dict[str, str] = field(default_factory=dict)  # klucze małymi literami
    client: str = ""

    def forwarded(self) -> dict[str, str]:
        return {
            k: v
            for k, v in self.headers.items()
            if k not in _TRANSPORT and not k.startswith("mcp-")
        }


@dataclass(frozen=True)
class CallResult:
    status: int
    body: Any = None
    is_error: bool = False

    def structured(self) -> dict[str, Any]:
        return {"status": self.status, "body": self.body}

    def text(self) -> str:
        return json.dumps(self.structured(), ensure_ascii=False, default=str)


def failure(status: int, code: str, message: str) -> CallResult:
    return CallResult(status, {"error": {"code": code, "message": message}}, is_error=True)


def as_text(value: Any) -> str:
    """Argument jako parametr adresu albo nagłówek."""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)
