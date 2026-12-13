"""Silniki agenta: wymienne programy, które prowadzą rozmowę i wołają narzędzia MCP."""

from modules.agent.engines.base import Engine, Event, Job, Status
from modules.agent.engines.claude_cli import ClaudeCli
from modules.agent.engines.openhands import OpenHands

REGISTRY: dict[str, Engine] = {"claude-cli": ClaudeCli(), "openhands": OpenHands()}

__all__ = ["REGISTRY", "Engine", "Event", "Job", "Status"]
