"""Wykonanie narzędzia systemu tą samą drogą co przez HTTP: mock, temat albo kolejka."""

import json
from typing import Any

from app.core.errors import DomainError
from modules.events import publish_event
from modules.mcp_server.results import Caller, CallResult, as_text, failure
from modules.mcp_server.schemas import McpTool, path_params
from modules.queues import publish_message
from modules.runtime import handle_mock, record_access
from modules.soap import parse_response, render_request

SOURCE = "mcp"


def split_rest(
    tool: McpTool, arguments: dict[str, Any]
) -> tuple[str, dict[str, str], dict[str, str], Any]:
    """Argumenty → (ścieżka, query, nagłówki, ciało). Nieznany argument to parametr query."""
    rest = dict(arguments)
    body = rest.pop("body", None)
    path = str(tool.ref["path"])
    for name in path_params(path):
        value = as_text(rest.pop(name, ""))
        if not value or "/" in value:
            raise DomainError("mcp.bad_argument", f"Podaj parametr ścieżki „{name}” bez „/”.")
        path = path.replace("{" + name + "}", value)
    headers = {
        name.lower(): as_text(rest.pop(name)) for name in tool.ref["headers"] if name in rest
    }
    return path, {k: as_text(v) for k, v in rest.items() if v is not None}, headers, body


def _soap_result(status: int, body: Any) -> CallResult:
    try:
        parsed = parse_response(str(body))
    except ValueError:  # własne ciało awarii, które nie jest kopertą
        return CallResult(status, str(body), is_error=status >= 400)
    fault = parsed["fault"]
    if fault:
        return CallResult(
            status,
            {"error": {"code": fault["code"], "message": fault["string"]}},
            is_error=True,
        )
    return CallResult(status, parsed["body"], is_error=status >= 400)


async def _mock(session: Any, tool: McpTool, args: dict[str, Any], caller: Caller) -> CallResult:
    is_soap = tool.kind == "soap"
    query: dict[str, str] = {}
    headers = caller.forwarded()
    if is_soap:
        method, path = "POST", ""
        text = render_request(str(tool.ref["operation"]), args.get("body") or {})
        headers["content-type"] = "text/xml"
    else:
        method = str(tool.ref["method"])
        path, query, extra, body = split_rest(tool, args)
        headers |= extra | {"content-type": "application/json"}
        text = "" if body is None else json.dumps(body, ensure_ascii=False)
    status, answer, ctype = await handle_mock(
        session,
        is_soap=is_soap,
        system_slug=str(tool.ref["system"]),
        service_slug=str(tool.ref["service"]),
        method=method,
        path=path,
        query=query,
        headers=headers,
        body_text=text,
    )
    if ctype == "drop":
        return failure(0, "mcp.connection_reset", "Połączenie zerwane (symulowana awaria usługi).")
    if ctype == "xml":
        return _soap_result(status, answer)
    return CallResult(status, answer, is_error=status >= 400)


async def _publish(session: Any, tool: McpTool, args: dict[str, Any]) -> CallResult:
    payload = args.get("payload")
    if not isinstance(payload, dict):
        raise DomainError("mcp.bad_argument", "Argument „payload” musi być obiektem JSON.")
    headers = args.get("headers") or None
    if headers is not None and not isinstance(headers, dict):
        raise DomainError("mcp.bad_argument", "Argument „headers” musi być obiektem JSON.")
    channel = str(tool.ref["channel"])
    if tool.kind == "topic":
        key = args.get("key")
        entry = await publish_event(
            session,
            channel,
            payload,
            source=SOURCE,
            key=as_text(key) if key not in (None, "") else None,
            headers=headers,
        )
        body = {"messageId": entry.id, "state": entry.status}
        if entry.status == "ok":
            body |= {"partition": entry.partition, "offset": entry.offset}
        return CallResult(200, body)
    message = await publish_message(session, channel, payload, source=SOURCE, headers=headers)
    return CallResult(200, {"messageId": message.id, "state": message.state})


async def call_system_tool(
    session: Any, tool: McpTool, arguments: dict[str, Any], caller: Caller
) -> CallResult:
    """Błąd mocka i brokera wraca jako wynik z `is_error`. Każde wywołanie trafia do „Kto się łączy”."""
    try:
        if tool.kind in ("rest", "soap"):
            result = await _mock(session, tool, arguments, caller)
        else:
            result = await _publish(session, tool, arguments)
    except DomainError as exc:
        result = CallResult(exc.status, exc.to_body(), is_error=True)
    await record_access(
        session,
        system=str(tool.ref["system"]),
        kind=SOURCE,
        client=caller.client,
        target=tool.name,
        status=result.status,
    )
    return result
