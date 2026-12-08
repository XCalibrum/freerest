"""Zapis zagnieżdżony (rekord razem z relacjami) i korzenie agregatów po zmianie rekordów.

Zapis: relacja do przodu podana jako obiekt tworzy albo aktualizuje wskazywany rekord; relacja
wsteczna podana jako lista tworzy rekordy wskazujące na zapisywany. Przy aktualizacji lista jest
pełnym stanem: pozycje z `id` (albo identyfikatorem) są aktualizowane, nowe tworzone,
pominięte usuwane. Całość w jednym punkcie zapisu — błąd w dowolnej pozycji cofa wszystko.

Agregat: obiekt, którego `publish_expand` obejmuje listę wsteczną, „zmienia się” razem z rekordami
tej listy — `aggregate_roots` wskazuje, które rekordy nadrzędne to dotyczy.
"""

from dataclasses import dataclass
from typing import Any

from app.core.errors import DomainError, ValidationFailed
from modules.objects.models import ObjectDef, ObjectRecord
from modules.objects.records import (
    create_record,
    delete_record,
    query_records,
    resolve_ref,
    update_record,
)
from modules.objects.relations import (
    DEFAULT_LIMIT,
    MAX_DEPTH,
    ExpandTree,
    Relation,
    _all_defs,
    identifier,
    relations_in,
)


@dataclass(frozen=True)
class Change:
    """Zmiana rekordu: dane przed (`None` — nowy) i po (`None` — usunięty)."""

    object_key: str
    record_id: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None


async def write_nested(
    session: Any, owner_id: str, object_key: str, data: dict[str, Any], record_id: str | None = None
) -> tuple[ObjectRecord, ExpandTree, list[Change]]:
    """Tworzy (albo przy `record_id` aktualizuje) rekord razem z relacjami zagnieżdżonymi w `data`.

    Zwraca rekord, drzewo zapisanych relacji (do `expand` w odpowiedzi) i listę zmian."""
    defs = await _all_defs(session)
    by_key = {d.key: d for d in defs}
    obj = by_key.get(object_key)
    if obj is None:
        raise DomainError("objects.not_found", f"Obiekt „{object_key}” nie istnieje.", status=404)
    writer = _Writer(session, owner_id, defs, by_key)
    async with session.begin_nested():
        rec, tree = await writer.write(obj, data, record_id, "", 0)
    await session.commit()
    return rec, tree, writer.changes


class _Writer:
    def __init__(
        self, session: Any, owner_id: str, defs: list[ObjectDef], by_key: dict[str, ObjectDef]
    ) -> None:
        self.session = session
        self.owner_id = owner_id
        self.defs = defs
        self.by_key = by_key
        self.changes: list[Change] = []

    async def write(
        self,
        obj: ObjectDef,
        data: dict[str, Any],
        record_id: str | None,
        path: str,
        depth: int,
    ) -> tuple[ObjectRecord, ExpandTree]:
        if depth > MAX_DEPTH:
            raise DomainError(
                "objects.expand_too_deep",
                f"Zapis zagnieżdżony za głęboko (najwyżej {MAX_DEPTH} poziomy).",
            )
        data = dict(data)
        fields = {f["key"] for f in obj.fields_json if not f.get("hidden")}
        tree: ExpandTree = {}
        children: list[tuple[Relation, list[dict[str, Any]]]] = []
        for rel in relations_in(self.defs, obj):
            target = self.by_key.get(rel.target)
            if target is None or rel.name not in data:
                continue
            value = data[rel.name]
            if rel.kind == "one":
                if isinstance(value, dict):
                    sub_path = f"{path}{rel.name}."
                    data[rel.name], tree[rel.name] = await self._forward(
                        target, value, sub_path, depth
                    )
            elif rel.name not in fields:
                del data[rel.name]
                if value in (None, ""):
                    continue
                # SOAP z jedną pozycją daje słownik, nie listę
                items = value if isinstance(value, list) else [value]
                if not all(isinstance(i, dict) for i in items):
                    raise ValidationFailed([f"{path}{rel.name}: oczekiwana lista obiektów"])
                children.append((rel, items))
                tree[rel.name] = {}

        rec = await self._save(obj, data, record_id, path)
        for rel, items in children:
            await self._children(rec, rel, items, path, depth, tree[rel.name], bool(record_id))
        return rec, tree

    async def _save(
        self, obj: ObjectDef, data: dict[str, Any], record_id: str | None, path: str
    ) -> ObjectRecord:
        before: dict[str, Any] | None = None
        try:
            if record_id is None:
                rec = await create_record(self.session, self.owner_id, obj.key, data, commit=False)
            else:
                current = await self.session.get(ObjectRecord, record_id)
                before = dict(current.data_json) if current is not None else None
                rec = await update_record(self.session, record_id, data, commit=False)
        except ValidationFailed as exc:
            if not path:
                raise
            raise ValidationFailed([f"{path.rstrip('.')}: {i}" for i in exc.issues]) from None
        if before != rec.data_json:
            self.changes.append(Change(obj.key, rec.id, before, dict(rec.data_json)))
        return rec

    async def _match(self, target: ObjectDef, item: dict[str, Any]) -> ObjectRecord | None:
        """Istniejący rekord wskazany w pozycji przez `id` albo wartość identyfikatora."""
        key = identifier(target)
        for value in (item.get("id"), item.get(key) if key else None):
            if value not in (None, ""):
                found = await resolve_ref(self.session, target, value)
                if found is not None:
                    return found
        return None

    async def _one(
        self, target: ObjectDef, item: dict[str, Any], path: str, depth: int
    ) -> tuple[ObjectRecord, ExpandTree]:
        found = await self._match(target, item)
        if found is None and item.get("id") not in (None, ""):
            raise ValidationFailed([f"{path.rstrip('.')}: brak rekordu o id „{item['id']}”"])
        fields = {f["key"] for f in target.fields_json if not f.get("hidden")}
        data = {k: v for k, v in item.items() if k != "id" or "id" in fields}
        if found is not None and not data:
            return found, {}
        return await self.write(target, data, found.id if found else None, path, depth + 1)

    async def _forward(
        self, target: ObjectDef, item: dict[str, Any], path: str, depth: int
    ) -> tuple[str, ExpandTree]:
        rec, tree = await self._one(target, item, path, depth)
        return rec.id, tree

    async def _children(
        self,
        parent: ObjectRecord,
        rel: Relation,
        items: list[dict[str, Any]],
        path: str,
        depth: int,
        tree: ExpandTree,
        replace: bool,
    ) -> None:
        target = self.by_key[rel.target]
        current: list[ObjectRecord] = []
        if replace:
            current = await query_records(
                self.session, target.id, {rel.field: parent.id}, limit=DEFAULT_LIMIT + 1
            )
            # odczyt listy jest przycinany, więc odesłanie jej skasowałoby resztę
            if len(current) > DEFAULT_LIMIT:
                raise ValidationFailed(
                    [
                        f"{path}{rel.name}: ponad {DEFAULT_LIMIT} pozycji — zmieniaj je osobno "
                        "przez endpointy obiektu"
                    ]
                )
        kept: set[str] = set()
        for index, item in enumerate(items):
            rec, sub = await self._one(
                target, {**item, rel.field: parent.id}, f"{path}{rel.name}[{index}].", depth
            )
            kept.add(rec.id)
            _merge(tree, sub)
        for old in current:
            if old.id not in kept:
                before = dict(old.data_json)
                await delete_record(self.session, old.id, commit=False)
                self.changes.append(Change(target.key, old.id, before, None))


def _merge(into: ExpandTree, other: ExpandTree) -> None:
    for name, sub in other.items():
        _merge(into.setdefault(name, {}), sub)


async def aggregate_roots(session: Any, changes: list[Change]) -> list[tuple[ObjectDef, str]]:
    """Rekordy nadrzędne, których komunikat (`publish_expand`) niesie zmienione rekordy.

    Liczą się tylko łańcuchy list wstecznych od korzenia (`order` → `order-product` → …);
    zmiana rekordu wskazywanego do przodu (np. klienta) nie rozsyła zdarzeń po wszystkich,
    którzy na niego wskazują."""
    if not changes:
        return []
    defs = await _all_defs(session)
    by_key = {d.key: d for d in defs}
    found: dict[tuple[str, str], tuple[ObjectDef, str]] = {}
    for root in defs:
        for path in root.publish_expand or []:
            current = root
            chain: list[Relation] = []
            for name in path.split("."):
                rel = next((r for r in relations_in(defs, current) if r.name == name), None)
                if rel is None or rel.kind != "many" or rel.target not in by_key:
                    break
                chain.append(rel)
                current = by_key[rel.target]
                for change in changes:
                    if change.object_key != rel.source:
                        continue
                    for record_id in await _climb(session, chain, change):
                        found[(root.key, record_id)] = (root, record_id)
    return list(found.values())


async def _climb(session: Any, chain: list[Relation], change: Change) -> list[str]:
    """Id żywych rekordów korzenia nad zmienionym rekordem (przed i po zmianie)."""
    field = chain[-1].field
    ids = [str(d[field]) for d in (change.before, change.after) if d and d.get(field)]
    for rel in reversed(chain[:-1]):
        above: list[str] = []
        for record_id in ids:
            rec = await session.get(ObjectRecord, record_id)
            if rec is not None and rec.data_json.get(rel.field):
                above.append(str(rec.data_json[rel.field]))
        ids = above
    alive: list[str] = []
    for record_id in dict.fromkeys(ids):
        rec = await session.get(ObjectRecord, record_id)
        if rec is not None and rec.deleted_at is None:
            alive.append(record_id)
    return alive
