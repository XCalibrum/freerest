"""Opis narzędzia agenta i skróty do budowy schematów wejścia (JSON Schema)."""

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

_PATH_PARAM = re.compile(r"\{([a-z_]+)\}")

GROUPS: dict[str, str] = {
    "systems": "Systemy, usługi i endpointy",
    "objects": "Obiekty i rekordy",
    "channels": "Tematy, kolejki i generator",
    "connectors": "Łączniki, mapping i poświadczenia",
    "app": "Paczki, foldery, brokery i ustawienia",
}
COMMON = "common"  # zawsze dostępne: opisy formatów i załączniki rozmowy


@dataclass(frozen=True)
class ToolResult:
    """Wynik narzędzia: status HTTP (0 = zerwane połączenie) i treść."""

    status: int
    body: Any = None

    @property
    def is_error(self) -> bool:
        return self.status == 0 or self.status >= 400


class Api(Protocol):
    """Wywołanie API freeresta wewnątrz procesu."""

    async def call(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        json_body: Any = None,
        text: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> ToolResult: ...


@dataclass(frozen=True)
class ToolContext:
    api: Api
    files_dir: Path  # załączniki rozmowy


Handler = Callable[[ToolContext, dict[str, Any]], Awaitable[ToolResult]]


@dataclass(frozen=True)
class AgentTool:
    """Narzędzie z adresem API (`method` + `path`) albo z własną funkcją (`handler`).

    Argumenty z nawiasów w `path` idą do adresu, `query` do zapytania, reszta do ciała JSON.
    W GET i DELETE reszta idzie do zapytania. `body` wskazuje argument, który jest całym ciałem.
    """

    name: str
    group: str
    description: str
    props: dict[str, Any] = field(default_factory=dict)
    required: tuple[str, ...] = ()
    method: str = ""
    path: str = ""
    query: tuple[str, ...] = ()
    body: str = ""
    handler: Handler | None = None
    secret: tuple[str, ...] = ()  # argumenty ukrywane w zapisie rozmowy

    @property
    def path_params(self) -> list[str]:
        return _PATH_PARAM.findall(self.path)

    def input_schema(self) -> dict[str, Any]:
        required = list(dict.fromkeys([*self.path_params, *self.required]))
        schema: dict[str, Any] = {"type": "object", "properties": self.props}
        if required:
            schema["required"] = required
        return schema


def text(description: str = "", *enum: str) -> dict[str, Any]:
    out: dict[str, Any] = {"type": "string"}
    if description:
        out["description"] = description
    if enum:
        out["enum"] = list(enum)
    return out


def num(description: str = "") -> dict[str, Any]:
    return {"type": "integer", "description": description} if description else {"type": "integer"}


def flag(description: str = "") -> dict[str, Any]:
    return {"type": "boolean", "description": description} if description else {"type": "boolean"}


def obj(description: str = "") -> dict[str, Any]:
    return {"type": "object", "description": description} if description else {"type": "object"}


def items(of: dict[str, Any], description: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {"type": "array", "items": of}
    if description:
        out["description"] = description
    return out


def api_tool(
    group: str,
    name: str,
    route: str,
    description: str,
    props: dict[str, Any] | None = None,
    required: tuple[str, ...] = (),
    **extra: Any,
) -> AgentTool:
    """`route` = „METODA /ścieżka”."""
    method, path = route.split(" ", 1)
    return AgentTool(
        name=name,
        group=group,
        description=description,
        props=props or {},
        required=required,
        method=method,
        path=path,
        **extra,
    )
