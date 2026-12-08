"""Logika folderów: grupy zasobów tego samego rodzaju i porządkowanie referencji."""

from typing import Any

from sqlalchemy import select, update

from app.core.errors import DomainError, ValidationFailed
from app.core.text import slugify
from modules.connectors import ConnectorDef
from modules.folders.models import FOLDER_COLORS, KINDS, FolderDef
from modules.objects import ObjectDef
from modules.systems import SystemDef


def _check_kind(kind: str) -> str:
    if kind not in KINDS:
        raise ValidationFailed([f"nieznany rodzaj foldera: {kind}"])
    return kind


def _check_color(color: str) -> str:
    if color not in FOLDER_COLORS:
        raise ValidationFailed([f"nieznany kolor foldera: {color}"])
    return color


async def create_folder(session: Any, owner_id: str, body: dict[str, Any]) -> FolderDef:
    kind = _check_kind(str(body.get("kind", "")))
    slug = slugify(str(body.get("slug") or body.get("name") or ""))
    if not slug:
        raise ValidationFailed(["nazwa foldera musi dawać się zamienić na klucz"])
    if await get_folder(session, kind, slug, required=False) is not None:
        raise DomainError("folders.slug_taken", f"Folder „{slug}” już istnieje.")
    parent = slugify(str(body.get("parent", "")))
    if parent:
        await get_folder(session, kind, parent)
    folder = FolderDef(
        kind=kind,
        slug=slug,
        parent=parent,
        name=str(body.get("name", slug)),
        description=str(body.get("description", "")),
        color=_check_color(str(body.get("color", "blue"))),
        owner_id=owner_id,
    )
    session.add(folder)
    await session.commit()
    return folder


async def get_folder(session: Any, kind: str, slug: str, required: bool = True) -> FolderDef | None:
    folder = await session.scalar(
        select(FolderDef).where(FolderDef.kind == kind, FolderDef.slug == slug)
    )
    if folder is None and required:
        raise DomainError("folders.not_found", f"Folder „{slug}” nie istnieje.", status=404)
    return folder


async def list_folders(session: Any, kind: str) -> list[FolderDef]:
    _check_kind(kind)
    rows = await session.scalars(
        select(FolderDef).where(FolderDef.kind == kind).order_by(FolderDef.slug)
    )
    return list(rows)


async def update_folder(session: Any, folder_id: str, patch: dict[str, Any]) -> FolderDef:
    folder = await session.get(FolderDef, folder_id)
    if folder is None:
        raise DomainError("folders.not_found", "Folder nie istnieje.", status=404)
    if "name" in patch:
        folder.name = str(patch["name"])
    if "description" in patch:
        folder.description = str(patch["description"])
    if "color" in patch:
        folder.color = _check_color(str(patch["color"]))
    if "parent" in patch:
        parent = slugify(str(patch["parent"]))
        if parent and parent == folder.slug:
            raise ValidationFailed(["folder nie może być własnym rodzicem"])
        if parent:
            # nowy rodzic nie może być samym folderem ani jego potomkiem
            node: FolderDef | None = await get_folder(session, folder.kind, parent)
            while node is not None:
                if node.slug == folder.slug:
                    raise ValidationFailed(["folder nie może zagnieździć się w sobie"])
                node = (
                    await get_folder(session, folder.kind, node.parent, required=False)
                    if node.parent
                    else None
                )
        folder.parent = parent
    await session.commit()
    return folder


async def delete_folder(session: Any, folder_id: str) -> None:
    """Usuwa folder, zdejmuje go z zasobów i podfoldery przenosi na poziom wyżej."""
    folder = await session.get(FolderDef, folder_id)
    if folder is None:
        raise DomainError("folders.not_found", "Folder nie istnieje.", status=404)
    model = {"system": SystemDef, "object": ObjectDef, "connector": ConnectorDef}[folder.kind]
    await session.execute(update(model).where(model.folder == folder.slug).values(folder=""))
    await session.execute(
        update(FolderDef)
        .where(FolderDef.kind == folder.kind, FolderDef.parent == folder.slug)
        .values(parent="")
    )
    await session.delete(folder)
    await session.commit()
