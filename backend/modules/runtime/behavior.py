"""Zachowania endpointu na magazynie rekordów: create, get, list, update, delete, set_field."""

import re
from typing import Any

from app.core.errors import DomainError
from modules.objects import (
    Change,
    expand_records,
    find_record,
    get_object_by_key,
    identifier,
    parse_expand,
    present_records,
    relations_of,
    write_nested,
)
from modules.objects import (
    delete_record as obj_delete_record,
)
from modules.objects import (
    get_record as obj_get_record,
)
from modules.objects import (
    query_records as obj_query,
)
from modules.runtime.interp import Ctx, render_template


async def _lookup(session: Any, obj_key: str, ident: Any) -> Any:
    """Rekord po identyfikatorze z żądania: pole-identyfikator obiektu albo wewnętrzne id."""
    if obj_key:
        return await find_record(session, obj_key, str(ident))
    return await obj_get_record(session, str(ident))


# parametry zapytania sterujące odpowiedzią, nie filtry rekordów
_CONTROL = {"expand", "limit", "offset"}


def expand_tree(behavior: dict[str, Any], ctx: Ctx) -> dict[str, Any]:
    """Relacje do rozwinięcia: stała lista w spec (`expand`) plus — przy `expand_from_request` —
    `?expand=` (REST) albo element `<expand>` (SOAP)."""
    wanted: list[Any] = []
    fixed = behavior.get("expand")
    if fixed:
        wanted.extend(fixed if isinstance(fixed, list) else [fixed])
    if behavior.get("expand_from_request"):
        wanted.append((ctx.values.get("query") or {}).get("expand"))
        body = ctx.values.get("body")
        if isinstance(body, dict):
            wanted.append(body.get("expand"))
    return parse_expand(wanted)


def _limit(behavior: dict[str, Any]) -> int:
    try:
        return max(1, int(behavior.get("expand_limit") or 100))
    except (TypeError, ValueError):
        return 100


def _filters(behavior: dict[str, Any], ctx: Ctx) -> dict[str, str]:
    filters = {k: v for k, v in (ctx.values.get("query") or {}).items() if k not in _CONTROL}
    if not filters and behavior.get("filter_from_body"):
        filters = {
            k: str(v)
            for k, v in (ctx.values.get("body") or {}).items()
            if v not in (None, "") and k not in _CONTROL
        }
    return filters


async def expand_items(
    session: Any,
    obj_key: str,
    items: list[dict[str, Any]],
    tree: dict[str, Any],
    limit: int = 100,
    *,
    strict: bool = True,
) -> list[dict[str, Any]]:
    """Rozwija relacje rekordów mocka (wartości jawne, jak w samym mocku) i podaje je w kształcie
    dla odbiorcy: obiekt z identyfikatorem (`id_field`) bez wewnętrznego `id`, referencje jako
    wartości identyfikatora obiektu docelowego."""
    if not items or not obj_key:
        return items
    try:
        obj = await get_object_by_key(session, obj_key)
    except DomainError:
        if tree:
            raise
        return items
    if tree:
        await expand_records(session, obj, items, tree, limit=limit, strict=strict)
    return await present_records(session, obj, items, tree)


async def run_behavior(session: Any, behavior: dict[str, Any] | None, ctx: Ctx) -> Any:
    """Wykonuje zachowanie endpointu na magazynie rekordów."""
    if not behavior:
        return None
    kind = behavior.get("kind")
    obj_key = str(behavior.get("object", ""))

    async def note(rec: Any) -> None:
        """Zapamiętuje rekord w kontekście: wewnętrzne id i identyfikator widoczny w odpowiedzi."""
        ctx.rec_id = rec.id
        key = identifier(await get_object_by_key(session, obj_key)) if obj_key else ""
        ctx.ident = rec.data_json.get(key) if key else rec.id

    def pub(rec: Any) -> dict[str, Any]:
        return {"id": rec.id, **rec.data_json}

    async def shown(rec: Any, tree: dict[str, Any] | None = None) -> dict[str, Any]:
        await note(rec)
        return (await expand_items(session, obj_key, [pub(rec)], tree or {}))[0]

    async def save(data: dict[str, Any], record_id: str | None = None) -> Any:
        """Zapis rekordu z relacjami zagnieżdżonymi; odpowiedź niesie to, co zapisano."""
        rec, tree, changes = await write_nested(session, "mock", obj_key, data, record_id)
        ctx.changes.extend(changes)
        return await shown(rec, tree)

    if kind == "create":
        body_dict = ctx.values.get("body") or {}
        raw_map = behavior.get("map") or {}
        if behavior.get("skip_missing"):
            data = {}
            for k, v in raw_map.items():
                if isinstance(v, str):
                    m = re.fullmatch(r"\{\{\s*request\.body\.([a-zA-Z0-9_]+)\s*\}\}", v)
                    if m and m.group(1) not in body_dict:
                        continue
                data[k] = render_template(v, ctx)
        else:
            data = {k: render_template(v, ctx) for k, v in raw_map.items()}
        # relacje zagnieżdżone idą wprost z ciała: mapa pól ich nie zna
        if obj_key:
            obj = await get_object_by_key(session, obj_key)
            for rel in await relations_of(session, obj):
                value = body_dict.get(rel.name)
                if isinstance(value, dict) or (rel.kind == "many" and isinstance(value, list)):
                    data[rel.name] = value
        try:
            return await save(data)
        except DomainError as exc:
            if exc.code == "objects.value_taken":
                raise DomainError(
                    str(behavior.get("conflict_code", "service.conflict")),
                    str(exc.message),
                    status=int(behavior.get("conflict_status", 409)),
                ) from None
            raise
    if kind == "get":
        rec = await _lookup(session, obj_key, render_template(behavior.get("id", ""), ctx))
        await note(rec)
        tree = expand_tree(behavior, ctx)
        return (await expand_items(session, obj_key, [pub(rec)], tree, _limit(behavior)))[0]
    if kind == "list":
        obj = await get_object_by_key(session, obj_key)
        recs = await obj_query(session, obj.id, _filters(behavior, ctx))
        items = [pub(r) for r in recs]
        return await expand_items(
            session, obj_key, items, expand_tree(behavior, ctx), _limit(behavior)
        )
    if kind == "related":
        return await _related(session, behavior, ctx, obj_key)
    if kind == "update":
        rec = await _lookup(session, obj_key, render_template(behavior.get("id", ""), ctx))
        exclude = set(behavior.get("exclude_keys") or ["id"])
        incoming = {k: v for k, v in (ctx.values.get("body") or {}).items() if k not in exclude}
        return await save(incoming, rec.id)
    if kind == "delete":
        rec = await _lookup(session, obj_key, render_template(behavior.get("id", ""), ctx))
        snapshot = await shown(rec)
        before = dict(rec.data_json)
        await obj_delete_record(session, rec.id)
        ctx.changes.append(Change(obj_key, rec.id, before, None))
        return snapshot
    if kind == "set_field":
        rec = await _lookup(session, obj_key, render_template(behavior.get("id", ""), ctx))
        field = str(behavior.get("field", ""))
        value = render_template(behavior.get("value"), ctx)
        if rec.data_json.get(field) == value and behavior.get("if_already"):
            info = behavior["if_already"]
            raise DomainError(
                str(info.get("code", "service.conflict")),
                str(info.get("message", "Już ustawione.")),
                status=int(info.get("status", 409)),
            )
        return await save({field: value}, rec.id)
    return None


async def _related(session: Any, behavior: dict[str, Any], ctx: Ctx, obj_key: str) -> Any:
    """Sub-zasób relacji: `/order/{id}/client` → jeden rekord, `/order/{id}/order-product` → lista
    (z filtrami z zapytania i własnym `expand`)."""
    parent = await _lookup(session, obj_key, render_template(behavior.get("id", ""), ctx))
    obj = await get_object_by_key(session, obj_key)
    name = str(behavior.get("relation", ""))
    rel = next((r for r in await relations_of(session, obj) if r.name == name), None)
    if rel is None:
        raise DomainError(
            "objects.unknown_relation", f"Obiekt „{obj_key}” nie ma relacji „{name}”.", status=404
        )
    tree = expand_tree(behavior, ctx)
    if rel.kind == "one":
        ref = parent.data_json.get(rel.field)
        if not ref:
            raise DomainError(
                "objects.record_not_found", f"Rekord nie wskazuje „{name}”.", status=404
            )
        target = await obj_get_record(session, str(ref))
        item = {"id": target.id, **target.data_json}
        return (await expand_items(session, rel.target, [item], tree, _limit(behavior)))[0]
    target_def = await get_object_by_key(session, rel.target)
    filters = {**_filters(behavior, ctx), rel.field: parent.id}
    query = ctx.values.get("query") or {}
    try:
        limit = int(query.get("limit") or _limit(behavior))
        offset = int(query.get("offset") or 0)
    except ValueError:
        raise DomainError("app.validation", "limit i offset muszą być liczbami.") from None
    recs = await obj_query(session, target_def.id, filters, limit, offset)
    items = [{"id": r.id, **r.data_json} for r in recs]
    return await expand_items(session, rel.target, items, tree, _limit(behavior))
