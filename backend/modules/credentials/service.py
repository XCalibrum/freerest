"""Sejf poświadczeń (R17, kopia z abpm): sekrety do systemów docelowych, szyfrowane w spoczynku.

Sekret nigdy nie wraca przez API ani do logów. Odszyfrowuje go tylko ``resolve`` (wywołania
łączników). Każde użycie jest audytowane, bez wartości.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import crypto
from app.core.db import utcnow
from app.core.errors import DomainError, ValidationFailed
from modules.audit import AuditLog
from modules.credentials.kinds import validate
from modules.credentials.models import Credential
from modules.identity import ADMIN_ID

MAX_NAME = 120

#: sprawdzenie użycia poświadczenia przez inne moduły: (sesja, id) → lista „kto używa”
UsageCheck = Callable[[AsyncSession, str], Awaitable[list[str]]]
_usage_checks: list[UsageCheck] = []


def set_usage_checks(checks: list[UsageCheck]) -> None:
    """Port podpinany w ``app/wiring.py`` (łączniki zgłaszają użycie poświadczeń)."""
    _usage_checks[:] = list(checks)


@dataclass
class ResolvedCredential:
    """Odszyfrowane poświadczenie: żyje tylko w pamięci wykonawcy wywołania."""

    id: str
    name: str
    kind: str
    secret: dict[str, str] = field(repr=False)
    meta: dict[str, Any] = field(default_factory=dict)

    def __repr__(self) -> str:  # nigdy nie wypisuj sekretów w logach i wyjątkach
        return f"ResolvedCredential(name={self.name!r}, kind={self.kind!r})"


def _audit(session: AsyncSession, action: str, details: dict[str, Any], owner_id: str) -> None:
    session.add(AuditLog(action=action, details=details, owner_id=owner_id))


def _clean_name(name: str) -> str:
    clean = " ".join(str(name).split())
    if not 2 <= len(clean) <= MAX_NAME:
        raise ValidationFailed([f"name: nazwa od 2 do {MAX_NAME} znaków"])
    return clean


def _seal(cred_id: str, secret: dict[str, Any]) -> str:
    return crypto.seal(secret, f"credential:{cred_id}")[crypto.SEALED]


def _open(cred: Credential) -> dict[str, str]:
    data = crypto.unseal({crypto.SEALED: cred.ciphertext}, f"credential:{cred.id}")
    return {str(k): str(v) for k, v in data.items()}


def to_dict(cred: Credential, used_by: list[str] | None = None) -> dict[str, Any]:
    """Widok bez sekretu: tylko metadane."""
    out: dict[str, Any] = {
        "id": cred.id,
        "name": cred.name,
        "kind": cred.kind,
        "description": cred.description,
        "folder": cred.folder,
        "meta": cred.meta,
        "has_secret": bool(cred.ciphertext),
        "created_at": cred.created_at.isoformat() if cred.created_at else None,
        "rotated_at": cred.rotated_at.isoformat() if cred.rotated_at else None,
    }
    if used_by is not None:
        out["used_by"] = used_by
    return out


async def used_by(session: AsyncSession, cred_id: str) -> list[str]:
    found: list[str] = []
    for check in _usage_checks:
        found += await check(session, cred_id)
    return sorted(found)


async def _name_taken(session: AsyncSession, name: str, except_id: str | None = None) -> bool:
    stmt = select(Credential.id).where(func.lower(Credential.name) == name.lower())
    if except_id:
        stmt = stmt.where(Credential.id != except_id)
    return bool(await session.scalar(stmt))


def _taken() -> DomainError:
    return DomainError("credentials.name_taken", "Poświadczenie o tej nazwie już istnieje.", 409)


async def create(
    session: AsyncSession,
    *,
    name: str,
    kind: str,
    secret: dict[str, Any],
    meta: dict[str, Any] | None = None,
    description: str = "",
    folder: str = "",
    owner_id: str = ADMIN_ID,
) -> Credential:
    clean_name = _clean_name(name)
    clean_meta = validate(kind, secret, meta or {})
    if await _name_taken(session, clean_name):
        raise _taken()
    cred = Credential(
        name=clean_name,
        kind=kind,
        meta=clean_meta,
        description=description,
        folder=folder,
        owner_id=owner_id,
        ciphertext="",
    )
    session.add(cred)
    await session.flush()
    cred.ciphertext = _seal(cred.id, secret)
    _audit(
        session, "credential.create", {"id": cred.id, "name": clean_name, "kind": kind}, owner_id
    )
    await session.commit()
    return cred


async def get(session: AsyncSession, cred_id: str) -> Credential:
    cred = await session.get(Credential, cred_id)
    if cred is None:
        raise DomainError("credentials.not_found", "Nie ma takiego poświadczenia.", 404)
    return cred


async def find_by_name(session: AsyncSession, name: str) -> Credential | None:
    return await session.scalar(
        select(Credential).where(func.lower(Credential.name) == str(name).lower())
    )


async def update(session: AsyncSession, cred_id: str, body: dict[str, Any]) -> Credential:
    """Zmiana nazwy, opisu albo folderu (bez sekretu)."""
    cred = await get(session, cred_id)
    if "name" in body:
        clean = _clean_name(str(body["name"]))
        if await _name_taken(session, clean, except_id=cred.id):
            raise _taken()
        cred.name = clean
    if "description" in body:
        cred.description = str(body["description"] or "")
    if "folder" in body:
        cred.folder = str(body["folder"] or "")
    await session.commit()
    return cred


async def rotate(
    session: AsyncSession,
    cred_id: str,
    secret: dict[str, Any],
    meta: dict[str, Any] | None = None,
    kind: str | None = None,
    owner_id: str = ADMIN_ID,
) -> Credential:
    """Nowy sekret (albo same ustawienia, gdy ``secret`` pusty i rodzaj bez zmian)."""
    cred = await get(session, cred_id)
    new_kind = kind or cred.kind
    changed = new_kind != cred.kind
    base_meta = {} if changed else cred.meta
    if not changed and not secret:
        secret = _open(cred)
    clean_meta = validate(new_kind, secret, meta if meta is not None else base_meta)
    cred.kind = new_kind
    cred.ciphertext = _seal(cred.id, secret)
    cred.meta = clean_meta
    cred.rotated_at = utcnow()
    _audit(session, "credential.rotate", {"id": cred.id, "name": cred.name}, owner_id)
    await session.commit()
    return cred


async def delete(session: AsyncSession, cred_id: str, owner_id: str = ADMIN_ID) -> None:
    cred = await get(session, cred_id)
    users = await used_by(session, cred.id)
    if users:
        raise DomainError(
            "credentials.in_use",
            "To poświadczenie jest używane: " + ", ".join(users[:5]) + ".",
            409,
            issues=users,
        )
    await session.delete(cred)
    _audit(session, "credential.delete", {"id": cred_id, "name": cred.name}, owner_id)
    await session.commit()


async def list_all(session: AsyncSession, q: str = "", kind: str = "") -> list[Credential]:
    stmt = select(Credential)
    if q.strip():
        stmt = stmt.where(func.lower(Credential.name).contains(q.strip().lower()))
    if kind:
        stmt = stmt.where(Credential.kind == kind)
    return list(await session.scalars(stmt.order_by(func.lower(Credential.name))))


async def resolve(session: AsyncSession, cred_id: str, context: str = "") -> ResolvedCredential:
    """Jedyny odczyt sekretu. Audyt ``credential.use`` (bez wartości) trafia do sesji wołającego."""
    cred = await session.get(Credential, cred_id)
    if cred is None:
        raise DomainError(
            "credentials.missing", "Poświadczenie zostało usunięte. Dodaj je ponownie.", 424
        )
    try:
        secret = _open(cred)
    except Exception as exc:  # zły klucz instalacji albo uszkodzony szyfrogram
        raise DomainError(
            "credentials.unreadable",
            f"Nie można odczytać poświadczenia „{cred.name}”. Wprowadź je ponownie albo przywróć "
            "poprzedni klucz szyfrowania (FREEREST_SECRET_KEY_PREVIOUS).",
            424,
        ) from exc
    _audit(
        session,
        "credential.use",
        {"id": cred.id, "name": cred.name, "context": context},
        cred.owner_id,
    )
    return ResolvedCredential(
        id=cred.id, name=cred.name, kind=cred.kind, secret=secret, meta=dict(cred.meta)
    )
