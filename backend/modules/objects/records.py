"""Rekordy obiektów: walidacja i koercja wartości wg pól, zapis, odczyt, filtrowanie, miękkie usuwanie."""

import json
import re
from typing import Any

from sqlalchemy import select

from app.core.db import utcnow
from app.core.errors import DomainError, ValidationFailed
from modules.objects.models import ObjectDef, ObjectRecord
from modules.objects.relations import identifier
from modules.objects.service import _find_def, get_object

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _coerce(field: dict[str, Any], value: Any, issues: list[str]) -> Any:
    ftype, _key = field["type"], field["key"]
    if value is None or value == "":
        if field["required"]:
            issues.append(f"pole „{field['label']}” jest wymagane")
        return None
    if ftype == "text":
        return str(value)
    if ftype == "json":  # zagnieżdżony obiekt albo tablica z kontraktu API — bez spłaszczania
        if isinstance(value, str):
            try:
                return json.loads(value)
            except ValueError:
                return value
        return value
    if ftype == "number":
        try:
            return float(value)
        except (TypeError, ValueError):
            issues.append(f"pole „{field['label']}” musi być liczbą")
            return None
    if ftype == "boolean":
        if isinstance(value, bool):
            return value
        if str(value).lower() in {"true", "1", "tak"}:
            return True
        if str(value).lower() in {"false", "0", "nie"}:
            return False
        issues.append(f"pole „{field['label']}” musi być prawdą albo fałszem")
        return None
    if ftype == "date":
        text = str(value)[:10]
        if not _DATE_RE.match(text):
            issues.append(f"pole „{field['label']}” musi być datą (RRRR-MM-DD)")
            return None
        return text
    if ftype == "choice":
        # picklista otwarta: lista to tylko podpowiedź, każda wartość przechodzi
        if field.get("restricted", True) and str(value) not in field.get("options", []):
            issues.append(
                f"pole „{field['label']}” musi mieć jedną z opcji: {field.get('options')}"
            )
            return None
        return str(value)
    return str(value)  # reference sprawdzane wyżej


def _rule_issue(field: dict[str, Any], value: Any, default: str) -> str:
    message = str(field.get("rules", {}).get("message") or default)
    shown = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return (
        message.replace("{{field}}", field["key"])
        .replace("{{label}}", str(field.get("label") or field["key"]))
        .replace("{{value}}", shown)
    )


def _check_rules(field: dict[str, Any], value: Any, issues: list[str]) -> None:
    """Reguły pola (min/max, długość, wzorzec): pierwsza złamana daje jeden komunikat pola."""
    rules = field.get("rules") or {}
    if not rules or value is None:
        return
    label = field.get("label") or field["key"]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "min" in rules and value < rules["min"]:
            issues.append(_rule_issue(field, value, f"pole „{label}” musi być ≥ {rules['min']:g}"))
            return
        if "max" in rules and value > rules["max"]:
            issues.append(_rule_issue(field, value, f"pole „{label}” musi być ≤ {rules['max']:g}"))
            return
    if isinstance(value, str):
        if "min_length" in rules and len(value) < rules["min_length"]:
            issues.append(
                _rule_issue(
                    field,
                    value,
                    f"pole „{label}” musi mieć co najmniej {rules['min_length']} znaków",
                )
            )
            return
        if "max_length" in rules and len(value) > rules["max_length"]:
            issues.append(
                _rule_issue(
                    field, value, f"pole „{label}” może mieć najwyżej {rules['max_length']} znaków"
                )
            )
            return
        if "pattern" in rules and re.fullmatch(rules["pattern"], value) is None:
            issues.append(_rule_issue(field, value, f"pole „{label}” ma niepoprawny format"))


async def _save(session: Any, commit: bool) -> None:
    """`commit=False`: tylko flush — zatwierdza wywołujący (zapis zagnieżdżony)."""
    await (session.commit() if commit else session.flush())


async def _active_records(session: Any, object_id: str) -> list[ObjectRecord]:
    rows = list(
        await session.scalars(
            select(ObjectRecord).where(
                ObjectRecord.object_id == object_id, ObjectRecord.deleted_at.is_(None)
            )
        )
    )
    return rows


async def _resolve_record(session: Any, record_id: str) -> ObjectRecord:
    rec = await session.get(ObjectRecord, record_id)
    if rec is None or rec.deleted_at is not None:
        raise DomainError("objects.record_not_found", "Rekord nie istnieje.", status=404)
    return rec


async def get_record(session: Any, record_id: str) -> ObjectRecord:
    return await _resolve_record(session, record_id)


async def resolve_ref(session: Any, ref_def: ObjectDef, value: Any) -> ObjectRecord | None:
    """Rekord obiektu `ref_def` wskazany wartością pola referencji: wewnętrzne id albo —
    gdy obiekt ma identyfikator (`id_field`) — jego wartość (tak referencje widzi odbiorca)."""
    rec = await session.get(ObjectRecord, str(value))
    if rec is not None and rec.deleted_at is None and rec.object_id == ref_def.id:
        return rec
    key = identifier(ref_def)
    if key:
        for other in await _active_records(session, ref_def.id):
            if other.data_json.get(key) is not None and _same(other.data_json[key], str(value)):
                return other
    return None


async def find_record(session: Any, object_key: str, ident: str) -> ObjectRecord:
    """Rekord obiektu po identyfikatorze z adresu.

    Złożony identyfikator („kod/nazwa”) to wartości pól w kolejności: najpierw
    pole-identyfikator (`id_field`), potem pola zaznaczone jako `searchable`.
    i‑ta wartość z adresu musi równać się i‑temu polu. Gdy nic nie pasuje,
    wewnętrzne id rekordu."""
    obj = await _find_def(session, object_key)
    if obj is not None:
        values = [v for v in str(ident).split("/") if v != ""]
        keys = _search_keys(obj)
        if keys and len(values) <= len(keys):
            for rec in await _active_records(session, obj.id):
                if _matches_search(rec.data_json, keys, values):
                    return rec
    return await _resolve_record(session, str(ident))


def _search_keys(obj: ObjectDef) -> list[str]:
    """Kolejność pól w złożonym identyfikatorze: `id_field` (jeśli jest), potem `searchable`."""
    keys: list[str] = []
    if obj.id_field and obj.id_field not in {f["key"] for f in obj.fields_json if f.get("hidden")}:
        keys.append(obj.id_field)
    for f in obj.fields_json:
        if not f.get("hidden") and f.get("searchable") and f["key"] not in keys:
            keys.append(f["key"])
    return keys


def _matches_search(data: dict[str, Any], keys: list[str], values: list[str]) -> bool:
    """i‑ta wartość z adresu musi równać się i‑temu polu-search (kod/nazwa → {kod, nazwa})."""
    return all(
        data.get(keys[i]) is not None and _same(data.get(keys[i]), values[i])
        for i in range(len(values))
    )


def _same(value: Any, ident: str) -> bool:
    if str(value) == ident:
        return True
    try:
        return float(value) == float(ident)
    except (TypeError, ValueError):
        return False


async def _validate_data(
    session: Any, obj: ObjectDef, data: dict[str, Any], issues: list[str]
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for field in obj.fields_json:
        if field.get("hidden"):
            continue
        value = _coerce(field, data.get(field["key"]), issues)
        _check_rules(field, value, issues)
        if field["type"] == "reference" and value is not None:
            ref_def = await _find_def(session, field.get("reference", ""))
            ref_rec = await resolve_ref(session, ref_def, value) if ref_def is not None else None
            if ref_rec is not None:
                value = ref_rec.id
            else:
                issues.append(
                    f"pole „{field['label']}” wskazuje rekord spoza obiektu lub nie istnieje"
                )
                value = None
        if field["key"] in data or value is not None:
            out[field["key"]] = value
    for unknown in set(data) - {f["key"] for f in obj.fields_json if not f.get("hidden")}:
        issues.append(f"nieznane pole: {unknown}")
    return out


async def create_record(
    session: Any, owner_id: str, object_key: str, data: dict[str, Any], *, commit: bool = True
) -> ObjectRecord:
    obj = await _find_def(session, object_key)
    if obj is None:
        raise DomainError("objects.not_found", f"Obiekt „{object_key}” nie istnieje.", status=404)
    issues: list[str] = []
    values = await _validate_data(session, obj, data, issues)
    if issues:
        raise ValidationFailed(issues)
    for field in obj.fields_json:
        if field.get("unique") and field["key"] in values:
            for rec in await _active_records(session, obj.id):
                if rec.data_json.get(field["key"]) == values[field["key"]]:
                    raise DomainError(
                        "objects.value_taken",
                        f"Wartość pola „{field['label']}” jest już użyta.",
                        status=409,
                    )
    rec = ObjectRecord(object_id=obj.id, data_json=values, owner_id=owner_id)
    session.add(rec)
    await _save(session, commit)
    return rec


def _matches_text(rec: ObjectRecord, keys: list[str], needle: str) -> bool:
    """Fragment tekstu (bez wielkości liter) w id rekordu albo w którymś z jawnych pól."""
    if needle in rec.id.lower():
        return True
    return any(needle in str(rec.data_json.get(k, "")).lower() for k in keys)


async def query_records(
    session: Any,
    object_id: str,
    filters: dict[str, str],
    limit: int = 100,
    offset: int = 0,
    q: str = "",
) -> list[ObjectRecord]:
    """Rekordy pasujące dosłownie do filtrów i (opcjonalnie) zawierające fragment `q`
    w polu jawnym (bez maskowanych i ukrytych); `offset` + `limit` to strona wyniku."""
    obj = await get_object(session, object_id)
    needle = q.strip().lower()
    text_keys = [
        f["key"]
        for f in obj.fields_json
        if not f.get("masked")
        and not f.get("hidden")
        and f["type"] in {"text", "number", "choice", "date"}
    ]
    for f in obj.fields_json:
        if f["key"] in filters and f["type"] == "reference" and not f.get("hidden"):
            ref_def = await _find_def(session, f.get("reference", ""))
            ref_rec = await resolve_ref(session, ref_def, filters[f["key"]]) if ref_def else None
            if ref_rec is not None:
                filters = {**filters, f["key"]: ref_rec.id}
    out: list[ObjectRecord] = []
    skipped = 0
    for rec in await _active_records(session, object_id):
        if not all(str(rec.data_json.get(k, "")) == v for k, v in filters.items()):
            continue
        if needle and not _matches_text(rec, text_keys, needle):
            continue
        if skipped < offset:
            skipped += 1
            continue
        out.append(rec)
        if len(out) >= limit:
            break
    return out


async def update_record(
    session: Any, record_id: str, data: dict[str, Any], *, commit: bool = True
) -> ObjectRecord:
    rec = await _resolve_record(session, record_id)
    obj = await get_object(session, rec.object_id)
    issues: list[str] = []
    merged = {**rec.data_json, **data}
    values = await _validate_data(session, obj, merged, issues)
    if issues:
        raise ValidationFailed(issues)
    for field in obj.fields_json:
        if field.get("unique") and field["key"] in values:
            for other in await _active_records(session, obj.id):
                if other.id != rec.id and other.data_json.get(field["key"]) == values[field["key"]]:
                    raise DomainError(
                        "objects.value_taken",
                        f"Wartość pola „{field['label']}” jest już użyta.",
                        status=409,
                    )
    rec.data_json = values
    await _save(session, commit)
    return rec


async def delete_record(session: Any, record_id: str, *, commit: bool = True) -> None:
    rec = await _resolve_record(session, record_id)
    rec.deleted_at = utcnow()
    await _save(session, commit)
