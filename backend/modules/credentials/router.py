"""API poświadczeń. Sekret jest tylko do zapisu: odpowiedzi zawierają wyłącznie metadane."""

from typing import Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from app.core.db import get_session
from modules.credentials import service as svc
from modules.credentials.kinds import kinds_catalog
from modules.identity import current_user

router = APIRouter(prefix="/api/credentials", tags=["credentials"])


class CredentialIn(BaseModel):
    name: str = Field(max_length=200)
    kind: str = Field(max_length=40)
    secret: dict[str, str] = Field(max_length=10)
    meta: dict[str, str] = Field(default_factory=dict, max_length=10)
    description: str = Field(default="", max_length=2000)
    folder: str = Field(default="", max_length=120)


class RotateIn(BaseModel):
    secret: dict[str, str] = Field(default_factory=dict, max_length=10)
    meta: dict[str, str] | None = None
    kind: str | None = Field(default=None, max_length=40)


async def _view(session: Any, cred: Any) -> dict[str, Any]:
    return svc.to_dict(cred, await svc.used_by(session, cred.id))


@router.get("")
async def list_credentials(
    q: str = "", kind: str = "", session=Depends(get_session), user=Depends(current_user)
) -> list[dict[str, Any]]:
    return [await _view(session, c) for c in await svc.list_all(session, q[:100], kind)]


@router.get("/kinds")
async def list_kinds(user=Depends(current_user)) -> list[dict[str, Any]]:
    return kinds_catalog()


@router.post("", status_code=201)
async def create_credential(
    body: CredentialIn, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    cred = await svc.create(
        session,
        name=body.name,
        kind=body.kind,
        secret=body.secret,
        meta=body.meta,
        description=body.description,
        folder=body.folder,
        owner_id=user.id,
    )
    return await _view(session, cred)


@router.get("/{cred_id}")
async def get_credential(
    cred_id: str, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return await _view(session, await svc.get(session, cred_id))


@router.patch("/{cred_id}")
async def update_credential(
    cred_id: str, body: dict[str, Any], session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return await _view(session, await svc.update(session, cred_id, body))


@router.put("/{cred_id}/secret")
async def rotate_credential(
    cred_id: str, body: RotateIn, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    cred = await svc.rotate(session, cred_id, body.secret, body.meta, body.kind, user.id)
    return await _view(session, cred)


@router.delete("/{cred_id}", status_code=204)
async def delete_credential(
    cred_id: str, session=Depends(get_session), user=Depends(current_user)
) -> Response:
    await svc.delete(session, cred_id, user.id)
    return Response(status_code=204)
