"""Wystawienie łączników na B (D31): REST `/connect/{łącznik}/{usługa}/{ścieżka}`, SOAP `POST /connect-soap/{łącznik}/{usługa}`."""

import json
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy import select

from app.core.db import get_session
from modules.connectors.engine import Outbound, run_operation
from modules.connectors.inbound import authorized, soap_inbound
from modules.connectors.models import ConnectorDef
from modules.connectors.xml_mapping import XmlBody
from modules.mapping import XsltError
from modules.runtime import record_access
from modules.soap import (
    SOAP12_NS,
    parse_envelope,
    render_fault,
    render_success,
    use_version_of,
    wrap_envelope,
)

router = APIRouter(tags=["connect"])
_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "QUERY"]


def _json(status: int, body: Any, headers: dict[str, str] | None = None) -> Response:
    if body is None or status in (204, 304):
        return Response(status_code=status)
    return Response(
        content=json.dumps(body, ensure_ascii=False),
        status_code=status,
        media_type="application/json",
        headers={k: v for k, v in (headers or {}).items() if k.lower().startswith("x-")},
    )


def _error(status: int, code: str, message: str) -> Response:
    return _json(status, {"error": {"code": code, "message": message}})


def match_path(template: str, concrete: str) -> dict[str, str] | None:
    """`/customers/{id}` vs `/customers/42` → `{"id": "42"}` albo `None`."""
    t_segs = [s for s in template.split("/") if s]
    c_segs = [s for s in concrete.split("/") if s]
    if len(t_segs) != len(c_segs):
        return None
    params: dict[str, str] = {}
    for t, c in zip(t_segs, c_segs, strict=True):
        if t.startswith("{") and t.endswith("}"):
            params[t[1:-1]] = c
        elif t != c:
            return None
    return params


def _client(request: Request) -> str:
    return request.client.host if request.client else ""


def _body(text: str) -> Any:
    if not text.strip():
        return None
    return json.loads(text)


def _find(conn: ConnectorDef | None, svc_slug: str, kind: str) -> dict[str, Any] | None:
    if conn is None:
        return None
    return next(
        (
            s
            for s in (conn.exposed or {}).get("services") or []
            if s.get("slug") == svc_slug and s.get("kind") == kind
        ),
        None,
    )


async def _rest(request: Request, session: Any, slug: str, svc_slug: str, path: str) -> Response:
    conn = await session.scalar(select(ConnectorDef).where(ConnectorDef.slug == slug))
    svc = _find(conn, svc_slug, "rest")
    if conn is None or svc is None:
        return _error(404, "connector.not_found", f"Nie ma usługi REST „{slug}/{svc_slug}”.")
    matched = [
        (op, match_path(str(op.get("path", "/")), path)) for op in svc.get("operations") or []
    ]
    matched = [(op, p) for op, p in matched if p is not None]
    if not matched:
        return _error(
            404, "connector.no_route", f"Usługa „{svc_slug}” nie wystawia ścieżki {path}."
        )
    hit = next(((op, p) for op, p in matched if op.get("method") == request.method), None)
    if hit is None:
        return _error(
            405,
            "connector.method_not_allowed",
            f"Metoda {request.method} nie jest wystawiona dla {path}.",
        )
    op, params = hit
    headers = {k.lower(): v for k, v in request.headers.items()}
    target = f"{request.method} /connect/{slug}/{svc_slug}{path}"
    if not authorized(svc, headers):
        await record_access(
            session,
            system=conn.slug,
            kind="connector",
            client=_client(request),
            target=target,
            status=401,
        )
        return _error(401, "connector.unauthorized", "Brak albo zły nagłówek uwierzytelniający.")
    try:
        body = _body((await request.body()).decode("utf-8", "replace"))
    except ValueError:
        return _error(400, "connector.bad_json", "Ciało żądania nie jest poprawnym JSON.")
    inbound = {
        "method": request.method,
        "path": params,
        "query": dict(request.query_params),
        "header": headers,
        "body": body,
    }
    out = await run_operation(
        session,
        conn,
        op["id"],
        inbound,
        source="rest",
        correlation_id=headers.get("x-correlation-id", ""),
    )
    await record_access(
        session,
        system=conn.slug,
        kind="connector",
        client=_client(request),
        target=target,
        status=out.status,
    )
    return _json(out.status, out.body, {**out.headers, "X-Correlation-Id": out.correlation_id})


@router.api_route("/connect/{slug}/{svc}", methods=_METHODS)
async def connect_root(
    request: Request, slug: str, svc: str, session=Depends(get_session)
) -> Response:
    return await _rest(request, session, slug, svc, "/")


@router.api_route("/connect/{slug}/{svc}/{path:path}", methods=_METHODS)
async def connect_rest(
    request: Request, slug: str, svc: str, path: str, session=Depends(get_session)
) -> Response:
    return await _rest(request, session, slug, svc, "/" + path)


def _fault(out: Outbound) -> tuple[str, str]:
    err = (out.body or {}).get("error") if isinstance(out.body, dict) else None
    if isinstance(err, dict):
        return str(err.get("code") or out.code), str(err.get("message") or "")
    return out.code or "connector.error", json.dumps(
        out.body, ensure_ascii=False
    ) if out.body else ""


def _xml(text: str, status: int) -> Response:
    media = "application/soap+xml" if SOAP12_NS in text[:400] else "text/xml"
    return Response(content=text, status_code=status, media_type=media)


@router.post("/connect-soap/{slug}/{svc_slug}")
async def connect_soap(
    request: Request, slug: str, svc_slug: str, session=Depends(get_session)
) -> Response:
    """Wejście SOAP: błąd zawsze jako `soap:Fault` (D19), sukces jako koperta `{operacja}Response`."""
    text = (await request.body()).decode("utf-8", "replace")
    use_version_of(text)
    conn = await session.scalar(select(ConnectorDef).where(ConnectorDef.slug == slug))
    svc = _find(conn, svc_slug, "soap")
    if conn is None or svc is None:
        return _xml(
            render_fault("connector.not_found", f"Nie ma usługi SOAP „{slug}/{svc_slug}”."), 404
        )
    try:
        operation, fields = parse_envelope(text)
    except Exception:
        await record_access(
            session,
            system=conn.slug,
            kind="connector",
            client=_client(request),
            target=f"{slug}/{svc_slug}",
            status=400,
        )
        return _xml(render_fault("connector.bad_envelope", "Niepoprawna koperta SOAP."), 400)
    op = next((o for o in svc.get("operations") or [] if o.get("operation") == operation), None)
    if op is None:
        names = ", ".join(str(o.get("operation")) for o in svc.get("operations") or [])
        return _xml(
            render_fault(
                "connector.unknown_operation",
                f"Usługa obsługuje operacje: {names or 'brak'}, nie {operation}.",
            ),
            400,
        )
    headers = {k.lower(): v for k, v in request.headers.items()}
    try:
        inbound = soap_inbound(conn, op, text, headers, fields)
    except XsltError as exc:
        return _xml(render_fault("connector.bad_envelope", str(exc)), 400)
    out = await run_operation(session, conn, op["id"], inbound, source="soap")
    await record_access(
        session,
        system=conn.slug,
        kind="connector",
        client=_client(request),
        target=f"SOAP {operation}",
        status=out.status,
    )
    if out.ok and isinstance(out.body, XmlBody):
        return _xml(wrap_envelope(out.body, use_version_of(text)), 200)
    if out.ok:
        return _xml(render_success(operation, out.body if out.body is not None else {}), 200)
    code, message = _fault(out)
    status = out.status if out.status >= 400 else 500
    return _xml(render_fault(code, message, server=status >= 500), status)
