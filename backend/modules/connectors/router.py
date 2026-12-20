"""API łączników: CRUD, duplikat, przebiegi, adresy wystawienia, plan mappingu i testery operacji."""

from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from app.core.db import get_session
from app.core.errors import DomainError
from modules.connectors import safer, shapes, xml_mapping
from modules.connectors import service as svc
from modules.connectors.calls import call_target, credential_for
from modules.connectors.engine import run_operation
from modules.connectors.spec import operations, target_config
from modules.connectors.targets import system_of
from modules.identity import current_user
from modules.mapping import XsltError
from modules.systems import public_base

router = APIRouter(prefix="/api/connectors", tags=["connectors"])


async def _view(session: Any, conn: Any) -> dict[str, Any]:
    return svc.to_dict(conn, await svc.last_run(session, conn.id))


@router.get("")
async def list_connectors(
    session=Depends(get_session), user=Depends(current_user)
) -> list[dict[str, Any]]:
    return [await _view(session, c) for c in await svc.list_all(session)]


@router.post("", status_code=201)
async def create_connector(
    body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return await _view(session, await svc.create(session, body, user.id))


@router.get("/{ref}")
async def get_connector(
    ref: str, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return await _view(session, await svc.get(session, ref))


@router.patch("/{ref}")
async def update_connector(
    ref: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return await _view(session, await svc.update(session, ref, body))


@router.delete("/{ref}", status_code=204)
async def delete_connector(
    ref: str, session=Depends(get_session), user=Depends(current_user)
) -> Response:
    await svc.remove(session, ref)
    return Response(status_code=204)


@router.post("/{ref}/duplicate", status_code=201)
async def duplicate_connector(
    ref: str, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return await _view(session, await svc.duplicate(session, ref, user.id))


@router.get("/{ref}/runs")
async def list_runs(
    ref: str,
    only_errors: bool = False,
    limit: int = 100,
    operation: str = "",
    session=Depends(get_session),
    user=Depends(current_user),
) -> list[dict[str, Any]]:
    return [r.public() for r in await svc.list_runs(session, ref, only_errors, limit, operation)]


@router.get("/{ref}/safer")
async def list_safer(
    ref: str, session=Depends(get_session), user=Depends(current_user)
) -> list[dict[str, Any]]:
    """Komunikaty odłożone przez safera (od najstarszego): `pending` czekają na próbę, `failed` na człowieka."""
    return [e.public() for e in await safer.list_entries(session, ref)]


@router.post("/{ref}/safer/{entry_id}/retry")
async def retry_safer(
    ref: str, entry_id: str, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    """Próba teraz. `delivered: true` = komunikat przekazany, wpis zniknął."""
    entry = await safer.retry_now(session, ref, entry_id)
    return {"delivered": entry is None, "entry": entry.public() if entry else None}


@router.delete("/{ref}/safer/{entry_id}", status_code=204)
async def delete_safer(
    ref: str, entry_id: str, session=Depends(get_session), user=Depends(current_user)
) -> Response:
    await safer.remove_entry(session, ref, entry_id)
    return Response(status_code=204)


@router.delete("/{ref}/safer")
async def clear_safer(
    ref: str, state: str = "failed", session=Depends(get_session), user=Depends(current_user)
) -> dict[str, int]:
    """Usuwa wpisy w danym stanie (`failed`, `pending`; pusty = wszystkie)."""
    return {"removed": await safer.clear(session, ref, state)}


@router.get("/{ref}/contract")
async def contract(
    ref: str, request: Request, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    conn = await svc.get(session, ref)
    base = public_base(str(request.base_url).rstrip("/"))
    return svc.contract(conn, base)


@router.get("/{ref}/mapping/{op_id}/{side}")
async def mapping_plan(
    ref: str,
    op_id: str,
    side: str,
    index: int = -1,
    session=Depends(get_session),
    user=Depends(current_user),
) -> dict[str, Any]:
    """Źródła, schemat celu i reguły mappingu połączenia (`zadanie`, `odpowiedz`, `blad` z `index`)."""
    return shapes.mapping_plan(await svc.get(session, ref), op_id, side, index)


@router.post("/{ref}/xslt/{op_id}/{side}")
async def xslt_preview(
    ref: str,
    op_id: str,
    side: str,
    body: dict[str, Any],
    session=Depends(get_session),
    user=Depends(current_user),
) -> dict[str, Any]:
    """Wejście XML arkusza z przykładu operacji i wynik transformacji (bez zapisu i bez wywołań)."""
    if side not in xml_mapping.KEYS:
        raise DomainError("connectors.no_side", "XSLT dotyczy żądania albo odpowiedzi.", 404)
    conn = await svc.get(session, ref)
    _, ex_svc, ex_op, tg_svc, tg_op = shapes.route_parts(conn, op_id)
    sheet = str(body.get("content") or "")
    try:
        if side == "zadanie":
            return xml_mapping.preview(side, ex_svc, ex_op, tg_svc, sheet)
        return xml_mapping.preview(side, tg_svc, tg_op, ex_svc, sheet)
    except XsltError as exc:
        raise DomainError("connectors.xslt", f"XSLT: {exc}", 400) from exc


@router.post("/{ref}/test-target/{op_id}")
async def test_target(
    ref: str,
    op_id: str,
    body: dict[str, Any],
    session=Depends(get_session),
    user=Depends(current_user),
) -> dict[str, Any]:
    """„Test połączenia” z operacją C: przykładowe ciało (domyślnie z operacji), bez mappingu."""
    conn = await svc.get(session, ref)
    found = operations(svc.target_services(conn)).get(op_id)
    if found is None:
        raise DomainError(
            "connectors.no_operation", "Nie ma takiej operacji systemu docelowego.", 404
        )
    target_svc, op = found
    payload = body.get("payload", op.get("request"))
    ctx = {"target": {"path": dict(body.get("path") or {}), "query": dict(body.get("query") or {})}}
    system = system_of(conn.target, target_svc)
    result = await call_target(
        session,
        conn,
        target_config(target_svc, op, system),
        payload,
        ctx,
        await credential_for(session, conn, system),
    )
    await session.commit()
    return result.to_dict()


@router.post("/{ref}/test/{op_id}")
async def test_operation(
    ref: str,
    op_id: str,
    body: dict[str, Any],
    session=Depends(get_session),
    user=Depends(current_user),
) -> dict[str, Any]:
    """Tester operacji B z UI: wejście jak od A, wynik i kroki (przebieg zapisany jako `test`)."""
    conn = await svc.get(session, ref)
    found = operations(svc.exposed_services(conn)).get(op_id)
    if found is None:
        raise DomainError("connectors.no_operation", "Nie ma takiej operacji.", 404)
    inbound = {
        "method": str(found[1].get("method") or "POST").upper(),
        "path": dict(body.get("path") or {}),
        "query": dict(body.get("query") or {}),
        "header": {str(k).lower(): str(v) for k, v in (body.get("header") or {}).items()},
        "body": body.get("body"),
    }
    out = await run_operation(session, conn, op_id, inbound, source="test")
    return out.to_dict()
