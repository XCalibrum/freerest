"""API mappingu: schematy do drzew edytora, katalog transformacji i podgląd wyniku na żywo."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.db import get_session
from modules.identity import current_user
from modules.mapping import sources
from modules.mapping.engine import MappingError, apply_mapping
from modules.mapping.schema import schema_tree
from modules.mapping.transforms import catalog
from modules.mapping.validate import coverage

router = APIRouter(prefix="/api/mapping", tags=["mapping"])


class DefinitionIn(BaseModel):
    definition: str = Field(max_length=5_000_000)
    operation: str = ""


class SampleIn(BaseModel):
    sample: str = Field(max_length=5_000_000)


class TreeIn(BaseModel):
    schema_: dict[str, Any] | None = Field(default=None, alias="schema")


class PreviewIn(BaseModel):
    rules: list[dict[str, Any]] = Field(default_factory=list)
    input: dict[str, Any] = Field(default_factory=dict)
    target_schema: dict[str, Any] | None = None


@router.get("/transforms")
async def transforms(user=Depends(current_user)) -> list[dict[str, Any]]:
    return catalog()


@router.post("/tree")
async def tree(body: TreeIn, user=Depends(current_user)) -> list[dict[str, Any]]:
    """Drzewo pól schematu (ta sama logika `$ref`/`allOf`/`oneOf` co silnik)."""
    return sources.described(body.schema_)["tree"]


@router.post("/operations")
async def operations(body: DefinitionIn, user=Depends(current_user)) -> list[dict[str, Any]]:
    return sources.list_operations(body.definition)


@router.post("/schema/from-definition")
async def from_definition(body: DefinitionIn, user=Depends(current_user)) -> dict[str, Any]:
    return sources.from_definition(body.definition, body.operation)


@router.get("/schema/from-endpoint/{endpoint_id}")
async def from_endpoint(
    endpoint_id: str, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return await sources.from_endpoint(session, endpoint_id)


@router.get("/schema/from-object/{key}")
async def from_object(
    key: str, session=Depends(get_session), user=Depends(current_user)
) -> dict[str, Any]:
    return await sources.from_object(session, key)


@router.post("/schema/from-sample")
async def from_sample(body: SampleIn, user=Depends(current_user)) -> dict[str, Any]:
    return sources.from_sample(body.sample)


@router.post("/preview")
async def preview(body: PreviewIn, user=Depends(current_user)) -> dict[str, Any]:
    """Wynik reguł na przykładowym wejściu i problemy (błędy wykonania i pokrycia celu)."""
    issues: list[dict[str, str]] = []
    result: dict[str, Any] | None = None
    try:
        result = apply_mapping(body.rules, body.input)
    except MappingError as exc:
        issues.append({"code": "mapping.failed", "path": exc.target, "message": exc.reason})
    if body.target_schema:
        issues += coverage(body.rules, schema_tree(body.target_schema))
    return {"result": result, "issues": issues}
