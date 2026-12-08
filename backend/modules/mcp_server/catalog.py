"""Co stoi pod adresem `/mcp/{rodzaj}/{klucz}`: narzędzia i sposób ich wywołania."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.core.errors import DomainError
from modules.connectors import get as get_connector
from modules.mcp_server.calls import call_system_tool
from modules.mcp_server.connector_calls import call_connector_tool
from modules.mcp_server.connector_tools import connector_tools
from modules.mcp_server.results import Caller, CallResult
from modules.mcp_server.schemas import McpTool
from modules.mcp_server.system_tools import system_tools
from modules.systems import get_system_by_slug

Call = Callable[[Any, McpTool, dict[str, Any], Caller], Awaitable[CallResult]]


@dataclass(frozen=True)
class Target:
    enabled: bool
    tools: list[McpTool]
    call: Call
    suspended: bool = False  # wyłączony łącznik nie odpowiada, choć MCP ma włączone
    excluded: frozenset[str] = frozenset()  # klucze usług i kanałów wyłączonych z MCP

    @property
    def exposed(self) -> list[McpTool]:
        """Narzędzia widoczne dla agenta. Nazwy liczone z całości, więc wyłączanie ich nie zmienia."""
        return [t for t in self.tools if t.group not in self.excluded]

    def headers(self) -> list[dict[str, Any]]:
        """Nagłówki, których wymagają wystawione narzędzia, z oczekiwanymi wartościami."""
        values: dict[str, set[str]] = {}
        for tool in self.exposed:
            for header, expected in tool.auth:
                values.setdefault(header, set()).add(expected)
        return [{"name": name, "values": sorted(values[name])} for name in sorted(values)]

    def groups(self) -> list[dict[str, Any]]:
        """Usługi i kanały z ich narzędziami (także wyłączone), w kolejności definicji."""
        out: dict[str, dict[str, Any]] = {}
        for tool in self.tools:
            group = out.setdefault(
                tool.group,
                {
                    "key": tool.group,
                    "label": tool.group_label,
                    "kind": tool.kind,
                    "enabled": tool.group not in self.excluded,
                    "tools": [],
                },
            )
            group["tools"].append(tool.public())
        return list(out.values())


def address(kind: str, slug: str) -> str:
    return f"/mcp/{kind}/{slug}"


async def resolve(session: Any, kind: str, slug: str) -> Target:
    if kind == "system":
        system = await get_system_by_slug(session, slug)
        return Target(
            enabled=bool(system.mcp_enabled),
            tools=await system_tools(session, system),
            call=call_system_tool,
            excluded=frozenset(system.mcp_excluded or []),
        )
    if kind == "connector":
        conn = await get_connector(session, slug)
        return Target(
            enabled=bool(conn.mcp_enabled),
            tools=connector_tools(conn),
            call=call_connector_tool,
            suspended=not conn.enabled,
            excluded=frozenset(conn.mcp_excluded or []),
        )
    raise DomainError("mcp.not_found", f"Nie ma serwera MCP „{kind}/{slug}”.", status=404)


async def resolve_enabled(session: Any, kind: str, slug: str) -> Target:
    target = await resolve(session, kind, slug)
    if not target.enabled or target.suspended:
        raise DomainError("mcp.disabled", f"Serwer MCP „{slug}” jest wyłączony.", status=404)
    return target
