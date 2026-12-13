"""Serwer MCP z zestawem narzędzi agenta: `POST /mcp/agent`, tylko z przepustką bieżącej odpowiedzi."""

import json
import logging
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.exceptions import MCPError
from mcp_types import (
    INVALID_PARAMS,
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
    TextContent,
    Tool,
)
from starlette.requests import Request
from starlette.routing import Route

from app.version import VERSION
from modules.agent import grants
from modules.agent.api import AppApi, run_tool
from modules.agent.toolset import ToolContext, tools_for

log = logging.getLogger("freerest.agent")
PATH = "/mcp/agent"
SERVER = "freerest"
MAX_RESULT_CHARS = 45_000


def _grant(ctx: Any) -> grants.Grant:
    found = grants.find(ctx.request.headers.get("authorization", ""))
    if found is None:  # przepustka wygasła w trakcie żądania
        raise MCPError(INVALID_PARAMS, "Przepustka agenta wygasła.")
    return found


def _render(value: Any) -> str:
    content = (
        value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    )
    if len(content) <= MAX_RESULT_CHARS:
        return content
    return (
        content[:MAX_RESULT_CHARS]
        + f"\n[Wynik ucięty: {MAX_RESULT_CHARS} z {len(content)} znaków. Zawęź zapytanie: limit, offset, filtr.]"
    )


async def _list_tools(ctx: Any, _: PaginatedRequestParams | None) -> ListToolsResult:
    return ListToolsResult(
        tools=[
            Tool(name=t.name, description=t.description, input_schema=t.input_schema())
            for t in tools_for(list(_grant(ctx).groups))
        ]
    )


async def _call_tool(ctx: Any, params: CallToolRequestParams) -> CallToolResult:
    grant = _grant(ctx)
    tool = next((t for t in tools_for(list(grant.groups)) if t.name == params.name), None)
    if tool is None:
        raise MCPError(INVALID_PARAMS, f"Nie ma narzędzia „{params.name}”.")
    context = ToolContext(api=AppApi(ctx.request.app), files_dir=grant.files_dir)
    try:
        result = await run_tool(tool, context, dict(params.arguments or {}))
        text, is_error = (
            _render(result.body if result.body is not None else {"ok": True}),
            result.is_error,
        )
        if result.status == 0:
            text = "Wywołanie nie powiodło się."
    except Exception:  # agent nie może dostać stacktrace ani surowego wyjątku
        log.exception("Narzędzie agenta %s zawiodło", params.name)
        text, is_error = "Wywołanie nie powiodło się.", True
    return CallToolResult(content=[TextContent(type="text", text=text)], is_error=is_error)


server: Server[Any] = Server(
    "freerest-agent", version=VERSION, on_list_tools=_list_tools, on_call_tool=_call_tool
)


class _Endpoint:
    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if grants.find(Request(scope).headers.get("authorization", "")) is None:
            body = {
                "error": {
                    "code": "agent.no_grant",
                    "message": "Narzędzia działają tylko w rozmowie.",
                }
            }
            await JSONResponse(status_code=401, content=body)(scope, receive, send)
            return
        manager = StreamableHTTPSessionManager(
            server,
            stateless=True,
            json_response=True,
            # dostęp daje tylko przepustka, a `Host` bywa nazwą, IP albo FQDN
            security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        )
        async with manager.run():
            await manager.handle_request(scope, receive, send)


def mount(app: FastAPI) -> None:
    app.router.routes.append(Route(PATH, _Endpoint(), methods=["POST"]))
