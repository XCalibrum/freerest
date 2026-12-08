"""Logika obiektów: definicje z polami i zapis/odczyt rekordów z walidacją."""

import copy
import re
from typing import Any

from sqlalchemy import delete, func, select

from app.core.errors import DomainError, ValidationFailed
from app.core.text import slugify
from modules.objects.models import ObjectDef, ObjectRecord
from modules.objects.ports import NullObjectProvisioner, ObjectProvisioner
from modules.objects.relations import (
    Relation,
    check_expand,
    check_relation_names,
    expand_paths,
    parse_expand,
    relations_in,
)

FIELD_TYPES = {"text", "number", "boolean", "date", "choice", "reference", "json"}
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# Instalacja ustawiana w app/wiring.py (NullObjectProvisioner albo ObjectCrudProvisioner).
provisioner: ObjectProvisioner = NullObjectProvisioner()


def set_provisioner(new: ObjectProvisioner) -> None:
    """Podmiana provisionera po starcie aplikacji (realne usługi albo atrapa w testach)."""
    global provisioner
    provisioner = new


def field_key(raw: dict[str, Any]) -> str:
    """Klucz pola: jawny identyfikator (`customerId`, `birth_date`) zostaje — to nazwa w kontrakcie
    API (import OpenAPI/WSDL); etykieta albo inny zapis zamienia się w slug."""
    explicit = str(raw.get("key") or "")
    if _IDENT.match(explicit):
        return explicit
    return slugify(explicit or str(raw.get("label") or ""))


def _reverse_name(raw: Any) -> str:
    """Nazwa relacji wstecznej (np. `items`): identyfikator zostaje, reszta → slug; pusta = domyślna."""
    text = str(raw or "").strip()
    return text if _IDENT.match(text) else slugify(text)


_RULE_NUMBERS = ("min", "max", "min_length", "max_length")


def norm_rules(raw: Any) -> dict[str, Any]:
    """Reguły walidacji pola: min/max (liczba), min_length/max_length (tekst), pattern (regex)
    i jeden komunikat `message` z bindingami `{{field}}`, `{{label}}`, `{{value}}`."""
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {}
    for name in _RULE_NUMBERS:
        value = raw.get(name)
        if value in (None, ""):
            continue
        try:
            out[name] = float(value) if name in ("min", "max") else int(value)
        except (TypeError, ValueError) as exc:
            raise ValidationFailed([f"reguła {name} musi być liczbą"]) from exc
    pattern = str(raw.get("pattern") or "")
    if pattern:
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ValidationFailed(
                [f"reguła pattern nie jest poprawnym wyrażeniem: {exc}"]
            ) from exc
        out["pattern"] = pattern
    message = str(raw.get("message") or "").strip()
    if message:
        out["message"] = message
    return out


def _norm_options(raw: Any) -> list[str]:
    """Klucze picklisty: bez pustych i powtórzeń, w kolejności wpisania."""
    out: list[str] = []
    for item in raw if isinstance(raw, list) else []:
        text = str(item).strip()
        if text and text not in out:
            out.append(text)
    return out


def _norm_field(raw: dict[str, Any], existing_keys: set[str]) -> dict[str, Any]:
    key = field_key(raw)
    if not key:
        raise ValidationFailed(
            ["podaj nazwę pola (etykietę albo klucz) złożoną z liter lub cyfr, np. „client”"]
        )
    if key in existing_keys:
        raise DomainError("objects.key_taken", f"Pole o kluczu „{key}” już istnieje.")
    ftype = raw.get("type", "text")
    if ftype not in FIELD_TYPES:
        raise ValidationFailed([f"nieznany typ pola: {ftype}"])
    field: dict[str, Any] = {
        "key": key,
        "label": raw.get("label") or key,
        "type": ftype,
        "required": bool(raw.get("required")),
        "unique": bool(raw.get("unique")),
        "masked": bool(raw.get("masked")),
        "searchable": bool(raw.get("searchable")),
    }
    if ftype == "choice":
        # picklista: klucze dodawane pojedynczo; zamknięta (domyślnie) przyjmuje tylko klucze z listy
        options = _norm_options(raw.get("options", []))
        restricted = raw.get("restricted", True) is not False
        if not options and restricted:
            raise ValidationFailed([f"pole „{key}” typu picklista musi mieć klucze"])
        field["options"] = options
        field["restricted"] = restricted
    if ftype == "reference":
        field["reference"] = slugify(str(raw.get("reference", "")))
        reverse = _reverse_name(raw.get("reverse_name"))
        if reverse:
            field["reverse_name"] = reverse
    rules = norm_rules(raw.get("rules"))
    if rules:
        field["rules"] = rules
    return field


async def _check_reference(session: Any, field: dict[str, Any]) -> None:
    if field["type"] != "reference":
        return
    ref = field.get("reference", "")
    if not ref or await _find_def(session, ref) is None:
        raise DomainError(
            "objects.reference_missing",
            f"Obiekt referencji „{ref}” nie istnieje. Najpierw go zdefiniuj.",
        )


def _ref_targets(fields: list[dict[str, Any]]) -> set[str]:
    return {
        str(f["reference"])
        for f in fields
        if f.get("type") == "reference" and not f.get("hidden") and f.get("reference")
    }


async def _sync_related(session: Any, keys: set[str], skip: str) -> None:
    """Obiekty, na które ktoś zaczął albo przestał wskazywać, mają inne relacje wsteczne —
    ich wygenerowane mocki dostają lub tracą endpointy relacji."""
    for key in sorted(keys - {skip}):
        other = await _find_def(session, key)
        if other is not None and other.systems:
            await provisioner.sync(session, other)


async def _publish_expand(session: Any, obj: ObjectDef, raw: Any) -> list[str]:
    """Relacje wzbogacające komunikaty kanałów pary; nieznana relacja → 400."""
    await check_expand(session, obj, parse_expand(raw))
    return expand_paths(raw)


async def _find_def(session: Any, key: str) -> ObjectDef | None:
    return await session.scalar(select(ObjectDef).where(ObjectDef.key == key))


async def create_object(
    session: Any,
    owner_id: str,
    key: str,
    name: str,
    description: str = "",
    fields: list[dict[str, Any]] | None = None,
    folder: str = "",
    systems: list[str] | None = None,
    publish_expand: Any = None,
) -> ObjectDef:
    """Deklaracja obiektu; `systems` od razu przypina go i wystawia mocki CRUD i kanały."""
    slug = slugify(key or name)
    if not slug:
        raise ValidationFailed(["nazwa obiektu musi dawać się zamienić na klucz"])
    if await _find_def(session, slug) is not None:
        raise DomainError("objects.key_taken", f"Obiekt o kluczu „{slug}” już istnieje.")
    obj = ObjectDef(
        key=slug,
        name=name or slug,
        description=description,
        folder=folder,
        owner_id=owner_id,
        fields_json=[],
        retired_keys=[],
    )
    used: set[str] = set()
    for raw in fields or []:
        field = _norm_field(raw, used)
        await _check_reference(session, field)
        used.add(field["key"])
        obj.fields_json.append(field)
    session.add(obj)
    try:
        await check_relation_names(session, obj)
        obj.publish_expand = await _publish_expand(session, obj, publish_expand)
    except DomainError:
        await session.rollback()
        raise
    await session.commit()
    for system_slug in systems or []:
        try:
            obj = await assign_object(session, obj.key, system_slug)
        except Exception:
            await session.delete(obj)
            await session.commit()
            raise
    targets = _ref_targets(obj.fields_json)
    if targets:
        await _sync_related(session, targets, obj.key)
        await session.commit()
    return obj


async def assign_object(
    session: Any, ref: str, system_slug: str, *, expose: bool = True, dead_letter: bool = True
) -> ObjectDef:
    """Przypina obiekt do systemu (0..N systemów na obiekt).

    `expose=True` (widok systemu) generuje pod tym systemem standardowe mocki CRUD
    i kanały pary (z DLT/DLQ, chyba że `dead_letter=False`); `expose=False` (paczki seed) tylko zapisuje przypisanie —
    usługi systemu są wtedy jawnie zdefiniowane w paczce.
    """
    obj = await get_object(session, ref)
    slug = slugify(system_slug)
    if not slug:
        raise ValidationFailed(["slug systemu musi dawać się zamienić na klucz"])
    if slug not in obj.systems:
        obj.systems = [*obj.systems, slug]
        await session.flush()
        if expose:
            try:
                await provisioner.provision(session, obj, slug, dead_letter=dead_letter)
            except Exception:
                await session.rollback()
                raise
        await session.commit()
    return obj


async def unassign_object(session: Any, ref: str, system_slug: str) -> ObjectDef:
    """Odepnij obiekt od systemu: usuń przypisanie i zasoby wydzielone dla tego systemu."""
    obj = await get_object(session, ref)
    slug = slugify(system_slug)
    if slug in obj.systems:
        obj.systems = [s for s in obj.systems if s != slug]
        await session.flush()
        try:
            await provisioner.unprovision(session, obj, slug)
        except Exception:
            await session.rollback()
            raise
        await session.commit()
    return obj


async def update_object(session: Any, object_id: str, patch: dict[str, Any]) -> ObjectDef:
    obj = await get_object(session, object_id)
    targets_before = _ref_targets(obj.fields_json)
    if "systems" in patch:
        wanted = [slugify(str(s)) for s in patch["systems"] or []]
        for old in [s for s in obj.systems if s not in wanted]:
            obj = await unassign_object(session, obj.key, old)
        for new in [s for s in wanted if s not in obj.systems]:
            obj = await assign_object(session, obj.key, new)
    if "name" in patch:
        obj.name = str(patch["name"])
    if "description" in patch:
        obj.description = str(patch["description"])
    if "folder" in patch:
        obj.folder = str(patch["folder"])
    if "id_field" in patch:
        wanted = str(patch["id_field"] or "")
        visible = {f["key"] for f in obj.fields_json if not f.get("hidden")}
        incoming = {field_key(r) for r in patch.get("fields", [])}
        if wanted and wanted not in visible | incoming:
            raise ValidationFailed(
                [f"identyfikator musi być jednym z pól obiektu, a nie „{wanted}”"]
            )
        obj.id_field = wanted
    if "fields" in patch:
        # praca na kopii: JSON w kolumnie musi dostać nowy obiekt, żeby zmiana trafiła do bazy
        current = copy.deepcopy(obj.fields_json)
        visible = {f["key"]: f for f in current if not f.get("hidden")}
        retired = list(obj.retired_keys)
        incoming = {field_key(r) for r in patch["fields"]}
        merged = [f for f in current if f.get("hidden")]
        seen: set[str] = {f["key"] for f in merged}
        for key, f in visible.items():
            if key not in incoming:
                f["hidden"] = True
                merged.append(f)
                seen.add(key)
                if key not in retired:
                    retired.append(key)
        for raw in patch["fields"]:
            key = field_key(raw)
            if key in visible and key in incoming and key not in seen:
                field = visible[key]
                field.update(
                    {
                        k: v
                        for k, v in raw.items()
                        if k in {"label", "required", "unique", "masked", "searchable"}
                    }
                )
                if field["type"] == "choice":
                    if "options" in raw:
                        field["options"] = _norm_options(raw.get("options"))
                    if "restricted" in raw:
                        field["restricted"] = raw.get("restricted") is not False
                    if field.get("restricted", True) and not field.get("options"):
                        raise ValidationFailed([f"pole „{key}” typu picklista musi mieć klucze"])
                if "rules" in raw:
                    rules = norm_rules(raw.get("rules"))
                    if rules:
                        field["rules"] = rules
                    else:
                        field.pop("rules", None)
                if field["type"] == "reference" and str(raw.get("reference", "")):
                    field["reference"] = slugify(str(raw["reference"]))
                    await _check_reference(session, field)
                if field["type"] == "reference" and "reverse_name" in raw:
                    reverse = _reverse_name(raw.get("reverse_name"))
                    if reverse:
                        field["reverse_name"] = reverse
                    else:
                        field.pop("reverse_name", None)
                merged.append(field)
                seen.add(key)
                continue
            if key in retired:
                raise DomainError(
                    "objects.key_taken", f"Klucz pola „{key}” jest już użyty (pole usunięte)."
                )
            field = _norm_field(raw, seen)
            await _check_reference(session, field)
            seen.add(field["key"])
            merged.append(field)
        obj.fields_json = merged
        obj.retired_keys = retired
        # usunięte pole przestaje być identyfikatorem: mocki wracają do wewnętrznego id
        if obj.id_field and obj.id_field not in {f["key"] for f in merged if not f.get("hidden")}:
            obj.id_field = ""
    try:
        await check_relation_names(session, obj)
        if "publish_expand" in patch:
            obj.publish_expand = await _publish_expand(session, obj, patch["publish_expand"])
    except DomainError:
        await session.rollback()
        raise
    await session.flush()
    try:
        await provisioner.sync(session, obj)
        await _sync_related(session, targets_before | _ref_targets(obj.fields_json), obj.key)
    except Exception:
        await session.rollback()
        raise
    await session.commit()
    return obj


def _rename_paths(
    paths: list[str],
    root: str,
    before: dict[str, list[Relation]],
    after: dict[str, list[Relation]],
    old_field: tuple[str, str],
    new_key: str,
) -> list[str]:
    """Ścieżki `expand` obiektu `root` po zmianie klucza pola: każdy segment-relację szuka się
    w relacjach sprzed zmiany i zamienia na nazwę tej samej relacji po zmianie (pole referencji
    to nazwa relacji do przodu, a domyślna nazwa wsteczna `{obiekt}_by_{pole}` też zawiera klucz)."""

    def same(rel: Relation) -> Relation | None:
        field = new_key if (rel.source, rel.field) == old_field else rel.field
        wanted = (rel.kind, rel.source, field, rel.target)
        return next(
            (
                c
                for cands in after.values()
                for c in cands
                if (c.kind, c.source, c.field, c.target) == wanted
            ),
            None,
        )

    out: list[str] = []
    for path in paths:
        current, segs = root, []
        for seg in path.split("."):
            rel = next((r for r in before.get(current, []) if r.name == seg), None)
            if rel is None:
                segs.append(seg)
                current = ""
                continue
            twin = same(rel)
            segs.append(twin.name if twin else seg)
            current = rel.target
        out.append(".".join(segs))
    return out


async def rename_field(session: Any, ref: str, old_key: str, new_key: str) -> ObjectDef:
    """Zmiana klucza (nazwy w API) istniejącego pola z migracją: wartości w rekordach, `id_field`,
    ścieżki `publish_expand` we wszystkich obiektach (relacje nazwane kluczem pola), a na końcu
    przegenerowanie mocków obiektu i obiektów powiązanych."""
    obj = await get_object(session, ref)
    new = field_key({"key": new_key})
    if not new:
        raise ValidationFailed(["podaj nowy klucz pola złożony z liter lub cyfr, np. „client”"])
    field = next((f for f in obj.fields_json if f["key"] == old_key and not f.get("hidden")), None)
    if field is None:
        raise DomainError("objects.field_not_found", f"Pole „{old_key}” nie istnieje.", status=404)
    if new == old_key:
        return obj
    taken = {f["key"] for f in obj.fields_json} | set(obj.retired_keys)
    if new in taken:
        raise DomainError("objects.key_taken", f"Klucz pola „{new}” jest już użyty.")

    defs = list(await session.scalars(select(ObjectDef)))
    before = {d.key: relations_in(defs, d) for d in defs}

    fields = copy.deepcopy(obj.fields_json)
    for f in fields:
        if f["key"] == old_key and not f.get("hidden"):
            f["key"] = new
            if f.get("label") == old_key:
                f["label"] = new
    obj.fields_json = fields
    if obj.id_field == old_key:
        obj.id_field = new

    after = {d.key: relations_in(defs, d) for d in defs}
    for d in defs:
        paths = list(d.publish_expand or [])
        if paths:
            renamed = _rename_paths(paths, d.key, before, after, (obj.key, old_key), new)
            if renamed != paths:
                d.publish_expand = renamed

    rows = await session.scalars(select(ObjectRecord).where(ObjectRecord.object_id == obj.id))
    for rec in rows:
        if old_key in rec.data_json:
            data = {(new if k == old_key else k): v for k, v in rec.data_json.items()}
            rec.data_json = data

    try:
        await check_relation_names(session, obj)
    except DomainError:
        await session.rollback()
        raise
    await session.flush()
    try:
        await provisioner.sync(session, obj)
        await _sync_related(session, _ref_targets(obj.fields_json), obj.key)
    except Exception:
        await session.rollback()
        raise
    await session.commit()
    return obj


async def get_object(session: Any, ref: str) -> ObjectDef:
    """Obiekt po kluczu albo po identyfikatorze — UI linkuje kluczem."""
    obj = await _find_def(session, ref)
    if obj is None:
        obj = await session.get(ObjectDef, ref)
    if obj is None:
        raise DomainError("objects.not_found", f"Obiekt „{ref}” nie istnieje.", status=404)
    return obj


async def get_object_by_key(session: Any, key: str) -> ObjectDef:
    return await get_object(session, key)


async def list_objects(
    session: Any,
    q: str = "",
    system: str = "",
    *,
    exclude_system: str = "",
    folder: str | None = None,
    offset: int = 0,
    limit: int | None = None,
) -> list[ObjectDef]:
    """Obiekty po kluczu; `q` szuka w kluczu i nazwie, `system` / `exclude_system` filtrują przypięcie.
    `offset` i `limit` tną wynik (obiektów może być tysiące — UI nie pobiera wszystkich)."""
    stmt = select(ObjectDef).order_by(ObjectDef.key)
    if q:
        needle = f"%{q.lower()}%"
        stmt = stmt.where(
            func.lower(ObjectDef.key).like(needle) | func.lower(ObjectDef.name).like(needle)
        )
    if folder is not None:
        stmt = stmt.where(ObjectDef.folder == folder)
    rows = list(await session.scalars(stmt))
    if system:
        slug = slugify(system)
        rows = [r for r in rows if slug in r.systems]
    if exclude_system:
        slug = slugify(exclude_system)
        rows = [r for r in rows if slug not in r.systems]
    end = None if limit is None else offset + max(limit, 0)
    return rows[max(offset, 0) : end]


async def folder_counts(session: Any) -> dict[str, int]:
    """Ile obiektów leży w każdym folderze (kafelki folderów bez pobierania wszystkich obiektów)."""
    rows = await session.execute(
        select(ObjectDef.folder, func.count())
        .where(ObjectDef.folder != "")
        .group_by(ObjectDef.folder)
    )
    return {str(folder): int(n) for folder, n in rows.all()}


async def unassign_object_system(session: Any, system_slug: str) -> None:
    """Zdejmuje system ze wszystkich obiektów przypisanych do usuniętego systemu."""
    slug = slugify(system_slug)
    for obj in list(await session.scalars(select(ObjectDef))):
        if slug in obj.systems:
            obj.systems = [s for s in obj.systems if s != slug]
    await session.commit()


async def rename_object_system(session: Any, old_slug: str, new_slug: str) -> None:
    """System zmienia nazwę API: podmienia jego klucz we wszystkich przypisaniach obiektów."""
    old, new = slugify(old_slug), slugify(new_slug)
    for obj in list(await session.scalars(select(ObjectDef))):
        if old in obj.systems:
            obj.systems = [new if s == old else s for s in obj.systems]
    await session.commit()


async def get_object_exposure(session: Any, ref: str, system_slug: str = "") -> dict[str, Any]:
    """Opis wygenerowanych usług REST/SOAP, tematu Kafka oraz exchange + kolejki dla tego systemu."""
    obj = await get_object(session, ref)
    return {
        "object": obj.public(),
        **(await provisioner.describe(session, obj, slugify(system_slug))),
    }


async def delete_object(session: Any, object_id: str) -> None:
    obj = await get_object(session, object_id)
    targets = _ref_targets(obj.fields_json)
    await provisioner.deprovision(session, obj)
    await session.execute(delete(ObjectRecord).where(ObjectRecord.object_id == obj.id))
    await session.delete(obj)
    await session.commit()
    if targets:
        await _sync_related(session, targets, obj.key)
        await session.commit()
