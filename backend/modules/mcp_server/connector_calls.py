"""Wykonanie narzędzia łącznika tą samą drogą co `/connect/**`, `/connect-soap/**` i wejście z kanału."""

from typing import Any

from app.core.errors import DomainError
from modules.connectors import (
    ConnectorDef,
    Outbound,
    XmlBody,
    authorized,
    get,
    run_operation,
    soap_inbound,
)
from modules.events import publish_event
from modules.mapping import XsltError
from modules.mcp_server.calls import SOURCE
from modules.mcp_server.results import Caller, CallResult, as_text, failure
from modules.mcp_server.schemas import McpTool, path_params
from modules.queues import publish_message
from modules.runtime import record_access
from modules.soap import parse_envelope, parse_response, render_request, wrap_envelope


def _find(conn: ConnectorDef, tool: McpTool) -> tuple[dict[str, Any], dict[str, Any]]:
    return next(
        (svc, op)
        for svc in conn.exposed["services"]
        for op in svc["operations"]
        if op["id"] == tool.ref["operation"]
    )


def _result(out: Outbound) -> CallResult:
    body = out.body
    if isinstance(body, XmlBody):  # wynik XSLT dla strony SOAP
        body = parse_response(wrap_envelope(body))["body"]
    return CallResult(out.status, body, is_error=not out.ok)


async def _rest(
    session: Any,
    conn: ConnectorDef,
    svc: dict[str, Any],
    op: dict[str, Any],
    args: dict[str, Any],
    caller: Caller,
) -> CallResult:
    headers = caller.forwarded()
    if not authorized(svc, headers):
        return failure(401, "connector.unauthorized", "Brak albo zły nagłówek uwierzytelniający.")
    rest = dict(args)
    body = rest.pop("body", None)
    params = {n: as_text(rest.pop(n, "")) for n in path_params(str(op.get("path") or ""))}
    if not all(params.values()):
        return failure(400, "mcp.bad_argument", "Podaj wszystkie parametry ścieżki.")
    inbound = {
        "method": op.get("method"),
        "path": params,
        "query": {k: as_text(v) for k, v in rest.items() if v is not None},
        "header": headers,
        "body": body,
    }
    return _result(
        await run_operation(
            session,
            conn,
            op["id"],
            inbound,
            source=SOURCE,
            correlation_id=headers.get("x-correlation-id", ""),
        )
    )


async def _soap(
    session: Any,
    conn: ConnectorDef,
    svc: dict[str, Any],
    op: dict[str, Any],
    args: dict[str, Any],
    caller: Caller,
) -> CallResult:
    envelope = render_request(
        str(op["operation"]),
        args.get("body") or {},
        str(svc.get("namespace") or "urn:freerest"),
        str(svc.get("soap_version") or "1.1"),
    )
    # pola z koperty, jak przy wejściu HTTP: mapping widzi te same typy
    _, fields = parse_envelope(envelope)
    try:
        inbound = soap_inbound(conn, op, envelope, caller.forwarded(), fields)
    except XsltError as exc:
        return failure(400, "connector.bad_envelope", str(exc))
    return _result(await run_operation(session, conn, op["id"], inbound, source=SOURCE))


async def _publish(
    session: Any, svc: dict[str, Any], op: dict[str, Any], args: dict[str, Any]
) -> CallResult:
    payload = args.get("payload")
    headers = args.get("headers") or None
    if not isinstance(payload, dict) or (headers is not None and not isinstance(headers, dict)):
        raise DomainError("mcp.bad_argument", "Argumenty „payload” i „headers” to obiekty JSON.")
    if svc["kind"] == "kafka":
        key = args.get("key")
        entry = await publish_event(
            session,
            str(op["topic"]),
            payload,
            source=SOURCE,
            key=as_text(key) if key not in (None, "") else None,
            headers=headers,
        )
        return CallResult(200, {"messageId": entry.id, "state": entry.status})
    message = await publish_message(
        session, str(op["queue"]), payload, source=SOURCE, headers=headers
    )
    return CallResult(200, {"messageId": message.id, "state": message.state})


async def call_connector_tool(
    session: Any, tool: McpTool, arguments: dict[str, Any], caller: Caller
) -> CallResult:
    conn = await get(session, str(tool.ref["connector"]))
    svc, op = _find(conn, tool)
    slug = conn.slug
    try:
        if tool.kind == "rest":
            result = await _rest(session, conn, svc, op, arguments, caller)
        elif tool.kind == "soap":
            result = await _soap(session, conn, svc, op, arguments, caller)
        else:
            result = await _publish(session, svc, op, arguments)
    except DomainError as exc:
        result = CallResult(exc.status, exc.to_body(), is_error=True)
    await record_access(
        session,
        system=slug,
        kind=SOURCE,
        client=caller.client,
        target=tool.name,
        status=result.status,
    )
    return result
