"""Relacje między obiektami wyliczane z pól `reference` i rozwijanie ich w rekordach (`expand`).

- relacja do przodu (`one`): pole referencji obiektu, nazwa = klucz pola; przy rozwinięciu
  id rekordu w tym polu zamienia się na cały rekord (albo `None`, gdy rekordu już nie ma);
- relacja wsteczna (`many`): inny obiekt wskazuje na ten swoim polem referencji; nazwa =
  `reverse_name` pola, domyślnie klucz obiektu źródłowego (`{obiekt}_by_{pole}`, gdy ten sam
  obiekt wskazuje kilkoma polami); przy rozwinięciu dochodzi klucz z listą rekordów.
"""

from dataclasses import asdict, dataclass
from typing import Any, Literal

from sqlalchemy import select

from app.core.errors import DomainError
from app.core.redaction import redact
from modules.objects.models import ObjectDef, ObjectRecord

# głębokość ścieżki `expand` (a.b.c.d.e); UI edytora komunikatu ma tę samą stałą
MAX_DEPTH = 5
DEFAULT_LIMIT = 100

ExpandTree = dict[str, "ExpandTree"]


@dataclass(frozen=True)
class Relation:
    name: str
    kind: Literal["one", "many"]
    source: str  # obiekt z polem referencji
    field: str  # klucz pola referencji w obiekcie źródłowym
    target: str  # obiekt, którego rekordy zwraca relacja

    def public(self) -> dict[str, Any]:
        return asdict(self)


def _ref_fields(obj: ObjectDef) -> list[dict[str, Any]]:
    return [
        f
        for f in obj.fields_json
        if f.get("type") == "reference" and not f.get("hidden") and f.get("reference")
    ]


def relations_in(defs: list[ObjectDef], obj: ObjectDef) -> list[Relation]:
    """Relacje obiektu `obj` wśród definicji `defs` (najpierw do przodu, potem wsteczne)."""
    out = [Relation(f["key"], "one", obj.key, f["key"], f["reference"]) for f in _ref_fields(obj)]
    for other in sorted(defs, key=lambda d: d.key):
        pointing = [f for f in _ref_fields(other) if f["reference"] == obj.key]
        for f in pointing:
            name = str(f.get("reverse_name") or "")
            if not name:
                name = other.key if len(pointing) == 1 else f"{other.key}_by_{f['key']}"
            out.append(Relation(name, "many", other.key, f["key"], other.key))
    return out


async def _all_defs(session: Any) -> list[ObjectDef]:
    return list(await session.scalars(select(ObjectDef)))


async def relations_of(session: Any, obj: ObjectDef) -> list[Relation]:
    return relations_in(await _all_defs(session), obj)


async def check_relation_names(session: Any, obj: ObjectDef) -> None:
    """Nazwy relacji nie mogą się powtarzać ani zasłaniać pól — w `obj` i w obiektach,
    na które `obj` wskazuje (ich relacje wsteczne właśnie się zmieniają)."""
    defs = await _all_defs(session)
    by_key = {d.key: d for d in defs}
    by_key[obj.key] = obj
    defs = list(by_key.values())
    affected = [
        obj,
        *(by_key[f["reference"]] for f in _ref_fields(obj) if f["reference"] in by_key),
    ]
    for target in affected:
        fields = {f["key"] for f in target.fields_json if not f.get("hidden")}
        seen: set[str] = set()
        for rel in relations_in(defs, target):
            clash = rel.name in seen or (rel.kind == "many" and rel.name in fields)
            if clash:
                raise DomainError(
                    "objects.relation_name_taken",
                    f"Nazwa relacji „{rel.name}” w obiekcie „{target.key}” jest już zajęta "
                    f"(pole albo inna relacja). Ustaw inną nazwę relacji wstecznej w polu "
                    f"„{rel.field}” obiektu „{rel.source}”.",
                )
            seen.add(rel.name)


def parse_expand(raw: Any) -> ExpandTree:
    """`"client,order-product.product"` albo lista takich napisów → drzewo nazw relacji."""
    parts: list[str] = []
    for item in raw if isinstance(raw, list) else [raw]:
        if item is None:
            continue
        parts.extend(p.strip() for p in str(item).split(","))
    tree: ExpandTree = {}
    for path in filter(None, parts):
        segs = [s.strip() for s in path.split(".") if s.strip()]
        if len(segs) > MAX_DEPTH:
            raise DomainError(
                "objects.expand_too_deep",
                f"Rozwinięcie „{path}” jest za głębokie (najwyżej {MAX_DEPTH} poziomy).",
            )
        node = tree
        for seg in segs:
            node = node.setdefault(seg, {})
    return tree


def _check_names(obj: ObjectDef, rels: dict[str, Relation], tree: ExpandTree) -> None:
    unknown = [name for name in tree if name not in rels]
    if unknown:
        known = ", ".join(rels) or "brak"
        raise DomainError(
            "objects.unknown_relation",
            f"Obiekt „{obj.key}” nie ma relacji: {', '.join(unknown)}. Dostępne: {known}.",
        )


async def check_expand(session: Any, obj: ObjectDef, tree: ExpandTree) -> None:
    """Sprawdza całe drzewo `expand` (także zagnieżdżenia) bez czytania rekordów."""
    if not tree:
        return
    defs = await _all_defs(session)
    by_key = {d.key: d for d in defs}

    def walk(current: ObjectDef, node: ExpandTree) -> None:
        rels = {r.name: r for r in relations_in(defs, current)}
        _check_names(current, rels, node)
        for name, sub in node.items():
            target = by_key.get(rels[name].target)
            if sub and target is not None:
                walk(target, sub)

    walk(obj, tree)


def expand_paths(raw: Any) -> list[str]:
    """Lista ścieżek `expand` w postaci kanonicznej (`a`, `a.b`) — do zapisu w definicji."""

    def flat(node: ExpandTree, prefix: str) -> list[str]:
        out: list[str] = []
        for name, sub in node.items():
            path = f"{prefix}{name}"
            out.extend(flat(sub, f"{path}.") if sub else [path])
        return out

    return flat(parse_expand(raw), "")


def _public(rec: ObjectRecord, masked: set[str] | None) -> dict[str, Any]:
    data = redact(rec.data_json, masked) if masked else rec.data_json
    return {"id": rec.id, **data}


def identifier(obj: ObjectDef) -> str:
    """Klucz pola-identyfikatora obiektu (`id_field`) albo "" — wtedy rekord jedzie z wewnętrznym `id`."""
    key = obj.id_field
    if key and any(f["key"] == key and not f.get("hidden") for f in obj.fields_json):
        return key
    return ""


async def present_records(
    session: Any, obj: ObjectDef, items: list[dict[str, Any]], tree: ExpandTree | None = None
) -> list[dict[str, Any]]:
    """Rekordy (`{"id", ...pola}` po `expand_records`) w kształcie dla odbiorcy mocka i komunikatu.

    Obiekt z identyfikatorem (`id_field`) nie niesie wewnętrznego `id`, a pole referencji
    wskazujące obiekt z identyfikatorem ma jego wartość zamiast wewnętrznego id — to samo
    w rozwiniętych relacjach, na każdym poziomie. Bez identyfikatorów nic się nie zmienia."""
    if not items:
        return items
    defs = await _all_defs(session)
    by_key = {d.key: d for d in defs}
    await _present(session, obj, items, tree or {}, defs, by_key)
    return items


async def _present(
    session: Any,
    obj: ObjectDef,
    items: list[dict[str, Any]],
    tree: ExpandTree,
    defs: list[ObjectDef],
    by_key: dict[str, ObjectDef],
) -> None:
    rels = {r.name: r for r in relations_in(defs, obj)}
    for name, sub in tree.items():
        rel = rels.get(name)
        target = by_key.get(rel.target) if rel else None
        if target is None:
            continue
        children: dict[int, dict[str, Any]] = {}
        for it in items:
            value = it.get(name)
            for child in value if isinstance(value, list) else [value]:
                if isinstance(child, dict):
                    children[id(child)] = child
        await _present(session, target, list(children.values()), sub, defs, by_key)
    shown: dict[str, dict[str, Any]] = {}
    for f in _ref_fields(obj):
        target = by_key.get(f["reference"])
        key = identifier(target) if target else ""
        ids = {str(it[f["key"]]) for it in items if it.get(f["key"])}
        if not (key and target and ids):
            continue
        rows = await session.scalars(
            select(ObjectRecord).where(
                ObjectRecord.id.in_(ids), ObjectRecord.object_id == target.id
            )
        )
        shown[f["key"]] = {r.id: r.data_json.get(key) for r in rows}
    own = identifier(obj)
    for it in items:
        for field_key, names in shown.items():
            value = names.get(str(it.get(field_key)))
            if value not in (None, ""):
                it[field_key] = value
        if own:
            it.pop("id", None)


def _masked(obj: ObjectDef) -> set[str]:
    return {f["key"] for f in obj.fields_json if f.get("masked")}


async def expand_records(
    session: Any,
    obj: ObjectDef,
    items: list[dict[str, Any]],
    tree: ExpandTree,
    *,
    limit: int = DEFAULT_LIMIT,
    mask: bool = False,
    strict: bool = True,
) -> list[dict[str, Any]]:
    """Dokłada do rekordów (`{"id", ...pola}`) relacje z drzewa, hurtem dla całej listy.

    Zmienia słowniki w miejscu i je zwraca. `mask=True` maskuje pola `masked`
    rekordów dociągniętych (API administracyjne); mocki zwracają wartości jawne.
    `strict=False` pomija gałęzie z relacją, której już nie ma (komunikaty: zapisana ścieżka
    mogła się zdezaktualizować po zmianie pól), zamiast przerywać całe rozwinięcie."""
    if not tree or not items:
        return items
    defs = await _all_defs(session)
    by_key = {d.key: d for d in defs}
    rels = {r.name: r for r in relations_in(defs, obj)}
    if strict:
        _check_names(obj, rels, tree)
    for name, sub in tree.items():
        rel = rels.get(name)
        if rel is None:
            continue
        target = by_key.get(rel.target)
        if target is None:
            continue
        masked = _masked(target) if mask else None
        if rel.kind == "one":
            ids = {str(it[rel.field]) for it in items if it.get(rel.field)}
            found: dict[str, dict[str, Any]] = {}
            if ids:
                rows = await session.scalars(
                    select(ObjectRecord).where(
                        ObjectRecord.id.in_(ids),
                        ObjectRecord.object_id == target.id,
                        ObjectRecord.deleted_at.is_(None),
                    )
                )
                found = {r.id: _public(r, masked) for r in rows}
            for it in items:
                ref = it.get(rel.field)
                it[name] = found.get(str(ref)) if ref else None
            children = list(found.values())
        else:
            parent_ids = {str(it["id"]) for it in items if it.get("id")}
            groups: dict[str, list[dict[str, Any]]] = {pid: [] for pid in parent_ids}
            rows = await session.scalars(
                select(ObjectRecord)
                .where(ObjectRecord.object_id == target.id, ObjectRecord.deleted_at.is_(None))
                .order_by(ObjectRecord.created_at, ObjectRecord.id)
            )
            for r in rows:
                pid = str(r.data_json.get(rel.field) or "")
                if pid in groups and len(groups[pid]) < limit:
                    groups[pid].append(_public(r, masked))
            for it in items:
                it[name] = groups.get(str(it.get("id")), [])
            children = [c for group in groups.values() for c in group]
        if sub and children:
            await expand_records(
                session, target, children, sub, limit=limit, mask=mask, strict=strict
            )
    return items
