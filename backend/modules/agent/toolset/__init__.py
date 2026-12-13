"""Zestaw narzędzi agenta: wszystko, co da się zrobić w aplikacji, jako narzędzia MCP."""

from modules.agent.toolset import app, channels, connectors, objects, systems
from modules.agent.toolset.spec import COMMON, GROUPS, AgentTool, ToolContext, ToolResult

ALL: list[AgentTool] = [
    *systems.TOOLS,
    *objects.TOOLS,
    *channels.TOOLS,
    *connectors.TOOLS,
    *app.TOOLS,
]
BY_NAME: dict[str, AgentTool] = {tool.name: tool for tool in ALL}


def tools_for(groups: list[str]) -> list[AgentTool]:
    """Narzędzia włączonych grup i wspólne."""
    wanted = {*groups, COMMON}
    return [tool for tool in ALL if tool.group in wanted]


__all__ = [
    "ALL",
    "BY_NAME",
    "COMMON",
    "GROUPS",
    "AgentTool",
    "ToolContext",
    "ToolResult",
    "tools_for",
]
