"""Opis narzędzia i budowa schematów wejścia (JSON Schema)."""

import re
from dataclasses import dataclass, field, replace
from typing import Any

from modules.mcp_server.naming import unique_names

_PATH_PARAM = re.compile(r"\{([^}/]+)\}")


@dataclass(frozen=True)
class McpTool:
    """Narzędzie z definicji. `kind` i `ref` mówią wykonaniu, co wywołać."""

    name: str
    description: str
    input_schema: dict[str, Any]
    kind: str  # rest | soap | topic | queue
    ref: dict[str, Any] = field(default_factory=dict)
    # (nagłówek, oczekiwana wartość) do informacji dla użytkownika. Agent tego nie widzi w `tools/list`.
    auth: tuple[tuple[str, str], ...] = ()
    group: str = ""  # klucz usługi albo kanału: tym włącza się i wyłącza narzędzia
    group_label: str = ""

    def public(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "kind": self.kind}


def named(tools: list[McpTool]) -> list[McpTool]:
    """Ostateczne nazwy: bez powtórek i w limicie długości."""
    names = unique_names([(t.name, f"{t.kind}:{sorted(t.ref.items())}") for t in tools])
    return [replace(t, name=n) for t, n in zip(tools, names, strict=True)]


def describe(*parts: Any) -> str:
    return ". ".join(str(p).strip().rstrip(".") for p in parts if p and str(p).strip())


def path_params(path: str) -> list[str]:
    return _PATH_PARAM.findall(path or "")


def object_schema(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "object", "properties": properties}
    if required:
        schema["required"] = required
    return schema


def body_schema(fields: list[str], required: set[str]) -> dict[str, Any]:
    """Pola bez typu: definicja endpointu go nie zna, więc agent może wysłać liczbę albo obiekt."""
    return object_schema({f: {} for f in fields}, [f for f in fields if f in required])


def topic_schema() -> dict[str, Any]:
    return object_schema(
        {
            "payload": {"type": "object", "description": "Treść komunikatu."},
            "key": {"type": "string", "description": "Klucz komunikatu (wybiera partycję)."},
            "headers": {"type": "object", "description": "Nagłówki komunikatu."},
        },
        ["payload"],
    )


def queue_schema() -> dict[str, Any]:
    return object_schema(
        {
            "payload": {"type": "object", "description": "Treść komunikatu."},
            "headers": {"type": "object", "description": "Nagłówki komunikatu."},
        },
        ["payload"],
    )
