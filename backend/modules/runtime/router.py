"""Router mocków: /mock/{system}/{service}/... i /soap/{system}/{service} plus aktywność."""

import json
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy import select

from app.core.db import get_session
from modules.identity import current_user
from modules.runtime import handle_mock
from modules.runtime.activity import list_activity, record_access
from modules.soap import SOAP12_NS

router = APIRouter(tags=["mock"])


class DroppedConnection(Response):
    """W5 „zerwane połączenie”: nagłówki obiecują ciało, które nigdy nie przychodzi.

    Serwer ASGI zamyka gniazdo po wyjątku w trakcie odpowiedzi, więc klient widzi
    przerwany transfer (RemoteProtocolError / connection reset), a nie status HTTP.
    """

    def __init__(self) -> None:
        super().__init__(status_code=200)

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-length", b"1024"), (b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": b'{"partial":', "more_body": True})
        raise ConnectionResetError("freerest: symulowane zerwanie połączenia")


_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "QUERY"]


def _headers(request: Request) -> dict[str, str]:
    return {k.lower(): v for k, v in request.headers.items()}


@router.api_route("/mock/{system_slug}/{service_slug}", methods=_METHODS)
async def mock_root(
    request: Request, system_slug: str, service_slug: str, session=Depends(get_session)
):
    return await _dispatch(request, session, False, system_slug, service_slug, "")


@router.api_route("/mock/{system_slug}/{service_slug}/{path:path}", methods=_METHODS)
async def mock_rest(
    request: Request, system_slug: str, service_slug: str, path: str, session=Depends(get_session)
):
    return await _dispatch(request, session, False, system_slug, service_slug, "/" + path)


@router.api_route("/soap/{system_slug}/{service_slug}", methods=["POST"])
async def mock_soap(
    request: Request, system_slug: str, service_slug: str, session=Depends(get_session)
):
    return await _dispatch(request, session, True, system_slug, service_slug, "")


async def _dispatch(
    request: Request, session: Any, is_soap: bool, system_slug: str, service_slug: str, path: str
) -> Response:
    body_text = (await request.body()).decode("utf-8", "replace")
    status, body, ctype = await handle_mock(
        session,
        is_soap=is_soap,
        system_slug=system_slug,
        service_slug=service_slug,
        method=request.method,
        path=path,
        query=dict(request.query_params),
        headers=_headers(request),
        body_text=body_text,
    )
    await record_access(
        session,
        system=system_slug,
        kind="soap" if is_soap else "rest",
        client=request.client.host if request.client else "",
        target=f"{request.method} {path}" if not is_soap else service_slug,
        status=status,
    )
    if ctype == "drop":
        return DroppedConnection()
    if ctype == "xml":
        return Response(content=str(body), status_code=status, media_type=_soap_media(body))
    if body is None or status in (204, 304):  # odpowiedź bez treści (np. DELETE → 204)
        return Response(status_code=status)
    return Response(
        content=json.dumps(body, ensure_ascii=False),
        status_code=status,
        media_type="application/json",
    )


def _soap_media(body: Any) -> str:
    """SOAP 1.2 odpowiada `application/soap+xml`, SOAP 1.1 — `text/xml`."""
    return "application/soap+xml" if SOAP12_NS in str(body)[:400] else "text/xml"


@router.get("/api/systems/{system_slug}/activity", tags=["activity"])
async def system_activity(
    system_slug: str,
    limit: int = 50,
    offset: int = 0,
    session=Depends(get_session),
    user=Depends(current_user),
):
    """Kto jest aktualnie podłączony: REST/SOAP i kanały tego systemu, od najnowszego.
    `limit`/`offset` = strona (w karcie przycisk „Pokaż więcej”)."""
    return await list_activity(session, system_slug, limit, offset)


@router.get("/api/services/{service_id}/calls", tags=["calls"])
async def service_calls(
    service_id: str, limit: int = 50, session=Depends(get_session), user=Depends(current_user)
):
    from modules.runtime.models import CallLog

    rows = await session.scalars(
        select(CallLog)
        .where(CallLog.service_id == service_id)
        .order_by(CallLog.created_at.desc())
        .limit(limit)
    )
    return [c.public() for c in rows]
