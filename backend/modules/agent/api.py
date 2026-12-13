"""Wywołania API freeresta wewnątrz procesu: te same reguły, walidacja i komunikaty co z UI."""

import json
import logging
from typing import Any
from urllib.parse import quote

import httpx
from fastapi import FastAPI

from app.core.config import get_settings
from app.core.errors import DomainError
from modules.agent.toolset import AgentTool, ToolContext, ToolResult

log = logging.getLogger("freerest.agent")
CLIENT = "agent"  # tak agent nazywa się w „Kto się łączy” i w źródle komunikatów


class AppApi:
    def __init__(self, app: FastAPI) -> None:
        self._app = app

    async def call(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        json_body: Any = None,
        text: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> ToolResult:
        transport = httpx.ASGITransport(app=self._app, client=(CLIENT, 0))
        base = f"http://localhost:{get_settings().api_port}"
        params = {k: _param(v) for k, v in (query or {}).items() if v is not None}
        body: dict[str, Any] = {}
        if text is not None:
            body["content"] = text.encode()
        elif json_body is not None:
            body["json"] = json_body
        async with httpx.AsyncClient(transport=transport, base_url=base, timeout=None) as client:  # noqa: S113 — wywołanie wewnątrz procesu
            try:
                response = await client.request(
                    method, path, params=params, headers=headers, **body
                )
            except Exception as exc:  # zerwane połączenie (awaria „reset”) albo błąd aplikacji
                log.warning("Wywołanie %s %s przerwane: %s", method, path, type(exc).__name__)
                return ToolResult(0)
        return ToolResult(response.status_code, _decode(response))


def _param(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _decode(response: httpx.Response) -> Any:
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError:
        return response.text


async def run_tool(tool: AgentTool, ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
    """Wykonuje narzędzie. Błędy domenowe wracają jako wynik, żeby agent mógł je poprawić."""
    missing = [name for name in tool.input_schema().get("required", []) if args.get(name) is None]
    unknown = sorted(set(args) - set(tool.props))
    if missing or unknown:
        issues = [f"{n}: pole wymagane" for n in missing] + [f"{n}: nieznane pole" for n in unknown]
        return ToolResult(
            400,
            {
                "error": {
                    "code": "agent.arguments",
                    "message": "Popraw argumenty.",
                    "issues": issues,
                }
            },
        )
    try:
        if tool.handler is not None:
            return await tool.handler(ctx, args)
        return await _call_route(tool, ctx, args)
    except DomainError as exc:
        return ToolResult(exc.status, exc.to_body())


async def _call_route(tool: AgentTool, ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
    values = dict(args)
    path = tool.path
    for name in tool.path_params:
        value = str(values.pop(name))
        if value.strip() in ("", ".", ".."):
            return ToolResult(
                400, {"error": {"code": "agent.arguments", "message": f"{name}: podaj wartość."}}
            )
        path = path.replace("{" + name + "}", quote(value, safe=""))
    query = {name: values.pop(name) for name in tool.query if name in values}
    if tool.method in ("GET", "DELETE"):
        return await ctx.api.call(tool.method, path, query={**query, **values})
    payload = values.get(tool.body, {}) if tool.body else values
    return await ctx.api.call(tool.method, path, query=query, json_body=payload)
