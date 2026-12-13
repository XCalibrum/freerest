"""Serwer MCP na SDK: Streamable HTTP, bezstanowo, `POST /mcp/{system|connector}/{klucz}`.

Menedżer sesji SDK powstaje na każde żądanie. Serwer nie ma stanu, a dzięki temu nie potrzebuje
`lifespan` aplikacji (testy API go nie uruchamiają)."""

import logging
import socket
from typing import Any
from urllib.parse import urlsplit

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

from app.core import db as dbmod
from app.core.config import advertised_host
from app.core.errors import DomainError
from app.version import VERSION
from modules.mcp_server.catalog import resolve_enabled
from modules.mcp_server.results import Caller, CallResult, failure

log = logging.getLogger("freerest.mcp")


def _where(ctx: Any) -> tuple[str, str]:
    params = ctx.request.path_params
    return params["kind"], params["slug"]


async def _list_tools(ctx: Any, _: PaginatedRequestParams | None) -> ListToolsResult:
    async with dbmod.holder.sessionmaker() as session:
        target = await resolve_enabled(session, *_where(ctx))
    return ListToolsResult(
        tools=[
            Tool(name=t.name, description=t.description, input_schema=t.input_schema)
            for t in target.exposed
        ]
    )


def _result(result: CallResult) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=result.text())],
        structured_content=result.structured(),
        is_error=result.is_error,
    )


async def _call_tool(ctx: Any, params: CallToolRequestParams) -> CallToolResult:
    request: Request = ctx.request
    caller = Caller(
        headers={k.lower(): v for k, v in request.headers.items()},
        client=request.client.host if request.client else "",
    )
    async with dbmod.holder.sessionmaker() as session:
        target = await resolve_enabled(session, *_where(ctx))
        tool = next((t for t in target.exposed if t.name == params.name), None)
        if tool is None:
            raise MCPError(INVALID_PARAMS, f"Nie ma narzędzia „{params.name}”.")
        try:
            return _result(await target.call(session, tool, dict(params.arguments or {}), caller))
        except Exception:  # agent nie może dostać stacktrace ani surowego wyjątku
            log.exception("Narzędzie MCP %s zawiodło", params.name)
            return _result(failure(500, "mcp.internal", "Wywołanie nie powiodło się."))


server: Server[Any] = Server(
    "freerest", version=VERSION, on_list_tools=_list_tools, on_call_tool=_call_tool
)


def _origin_allowed(origin: str) -> bool:
    """Ochrona przed DNS rebinding: przeglądarka z obcej strony nie wywoła narzędzi. Klient MCP
    spoza przeglądarki nie wysyła `Origin`."""
    if not origin:
        return True
    own = {"localhost", "127.0.0.1", "::1", advertised_host(), socket.gethostname()}
    own.add(socket.getfqdn())
    return (urlsplit(origin).hostname or "") in {name.lower() for name in own}


class _Endpoint:
    """Aplikacja ASGI: kontrola `Origin` i włączenia, potem transport z SDK."""

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        request = Request(scope)
        if not _origin_allowed(request.headers.get("origin", "")):
            await _refuse(403, "mcp.origin_denied", "Niedozwolony nagłówek Origin.")(
                scope, receive, send
            )
            return
        try:
            async with dbmod.holder.sessionmaker() as session:
                await resolve_enabled(
                    session, scope["path_params"]["kind"], scope["path_params"]["slug"]
                )
        except DomainError as exc:
            await _refuse(exc.status, exc.code, exc.message)(scope, receive, send)
            return
        manager = StreamableHTTPSessionManager(
            server,
            stateless=True,
            json_response=True,
            # `Host` bywa nazwą komputera, IP albo FQDN, więc chroni nas własna kontrola `Origin`
            security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        )
        async with manager.run():
            await manager.handle_request(scope, receive, send)


def _refuse(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def mount(app: FastAPI) -> None:
    app.router.routes.append(Route("/mcp/{kind}/{slug}", _Endpoint(), methods=["POST"]))
