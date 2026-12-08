"""API obiektów: definicje i rekordy."""

from typing import Any

from fastapi import APIRouter, Depends, Request

from app.core.db import get_session
from app.core.redaction import redact
from modules.identity import current_user
from modules.objects import records as rec_svc
from modules.objects import relations as rel_svc
from modules.objects import service as svc

router = APIRouter(prefix="/api/objects", tags=["objects"])


def _masked_keys(obj: Any) -> set[str]:
    return {f["key"] for f in obj.fields_json if f.get("masked")}


async def _shown(session: Any, obj: Any, recs: list[Any], expand: str = "") -> list[dict[str, Any]]:
    """Rekordy w kształcie API (`{id, data}`), zamaskowane, z relacjami z `expand`."""
    keys = _masked_keys(obj)
    items = [{"id": r.id, **redact(r.data_json, keys)} for r in recs]
    tree = rel_svc.parse_expand(expand)
    await rel_svc.expand_records(session, obj, items, tree, mask=True)
    return [{"id": it.pop("id"), "data": it} for it in items]


@router.get("")
async def list_objects(
    q: str = "",
    system: str = "",
    exclude_system: str = "",
    folder: str | None = None,
    offset: int = 0,
    limit: int | None = None,
    session=Depends(get_session),
    user=Depends(current_user),
):
    objs = await svc.list_objects(
        session,
        q,
        system,
        exclude_system=exclude_system,
        folder=folder,
        offset=offset,
        limit=limit,
    )
    return [o.public() for o in objs]


@router.get("/folder-counts")
async def folder_counts(session=Depends(get_session), user=Depends(current_user)):
    return await svc.folder_counts(session)


@router.post("")
async def create_object(
    body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    obj = await svc.create_object(
        session,
        user.id,
        body.get("key", ""),
        body.get("name", ""),
        body.get("description", ""),
        body.get("fields", []),
        folder=str(body.get("folder", "")),
        systems=[str(s) for s in body.get("systems") or []],
        publish_expand=body.get("publish_expand"),
    )
    return obj.public()


@router.get("/{object_id}/exposure")
async def get_object_exposure(
    object_id: str, system: str = "", session=Depends(get_session), user=Depends(current_user)
):
    return await svc.get_object_exposure(session, object_id, system)


@router.get("/{object_id}/relations")
async def get_relations(object_id: str, session=Depends(get_session), user=Depends(current_user)):
    """Relacje do przodu (pola referencji) i wsteczne (kto wskazuje na ten obiekt)."""
    obj = await svc.get_object(session, object_id)
    defs = await rel_svc._all_defs(session)
    names = {d.key: d.name for d in defs}
    return [
        {**r.public(), "target_name": names.get(r.target, r.target)}
        for r in rel_svc.relations_in(defs, obj)
    ]


@router.get("/{object_id}")
async def get_object(object_id: str, session=Depends(get_session), user=Depends(current_user)):
    return (await svc.get_object(session, object_id)).public()


@router.put("/{object_id}")
async def update_object(
    object_id: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    return (await svc.update_object(session, object_id, body)).public()


@router.post("/{object_id}/fields/{field_key}/rename")
async def rename_field(
    object_id: str,
    field_key: str,
    body: dict[str, Any],
    session=Depends(get_session),
    user=Depends(current_user),
):
    """Nowy klucz (nazwa w API) pola z migracją rekordów, identyfikatora i ścieżek komunikatów."""
    return (
        await svc.rename_field(session, object_id, field_key, str(body.get("key", "")))
    ).public()


@router.delete("/{object_id}")
async def delete_object(object_id: str, session=Depends(get_session), user=Depends(current_user)):
    await svc.delete_object(session, object_id)
    return {"ok": True}


@router.get("/{object_key}/records")
async def list_records(
    object_key: str, request: Request, session=Depends(get_session), user=Depends(current_user)
):
    obj = await svc.get_object_by_key(session, object_key)
    # `q` to wyszukiwanie fragmentu tekstu (lookup referencji), reszta parametrów to filtry dosłowne
    reserved = {"limit", "offset", "q", "expand"}
    filters = {k: v for k, v in request.query_params.items() if k not in reserved}
    limit = int(request.query_params.get("limit", "100"))
    offset = int(request.query_params.get("offset", "0"))
    q = request.query_params.get("q", "")
    recs = await rec_svc.query_records(session, obj.id, filters, limit, offset, q)
    return await _shown(session, obj, recs, request.query_params.get("expand", ""))


@router.get("/records/{record_id}")
async def get_record(
    record_id: str, expand: str = "", session=Depends(get_session), user=Depends(current_user)
):
    """Jeden rekord po wewnętrznym id — m.in. etykieta wybranej wartości w polu referencji."""
    rec = await rec_svc.get_record(session, record_id)
    obj = await svc.get_object(session, rec.object_id)
    return (await _shown(session, obj, [rec], expand))[0]


@router.post("/{object_key}/records")
async def create_record(
    object_key: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    rec = await rec_svc.create_record(session, user.id, object_key, body)
    obj = await svc.get_object(session, rec.object_id)
    return {"id": rec.id, "data": redact(rec.data_json, _masked_keys(obj))}


@router.patch("/records/{record_id}")
async def update_record(
    record_id: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
):
    rec = await rec_svc.update_record(session, record_id, body)
    obj = await svc.get_object(session, rec.object_id)
    return {"id": rec.id, "data": redact(rec.data_json, _masked_keys(obj))}


@router.delete("/records/{record_id}")
async def delete_record(record_id: str, session=Depends(get_session), user=Depends(current_user)):
    await rec_svc.delete_record(session, record_id)
    return {"ok": True}
