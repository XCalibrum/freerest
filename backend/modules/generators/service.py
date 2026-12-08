"""Generator: scenariusze publikacji (single/series/stream/burst) w tle, z postępem i stopem."""

import asyncio
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from app.core import db as dbmod
from app.core.errors import DomainError, ValidationFailed
from modules.events import get_topic, publish_event
from modules.generators.models import SCENARIOS, SOURCES, TARGETS, GeneratorRun
from modules.objects import (
    check_expand,
    expand_paths,
    expand_records,
    get_object,
    parse_expand,
    present_records,
    query_records,
)
from modules.queues import get_queue_by_slug, publish_message
from modules.runtime import Ctx, render_template

MAX_COUNT = 100_000
_tasks: dict[str, asyncio.Task[None]] = {}
_stops: dict[str, asyncio.Event] = {}


def _int(body: dict[str, Any], key: str, default: int, lo: int, hi: int) -> int:
    try:
        value = int(body.get(key, default))
    except (TypeError, ValueError) as exc:
        raise ValidationFailed([f"{key}: oczekiwana liczba całkowita"]) from exc
    if not lo <= value <= hi:
        raise ValidationFailed([f"{key}: dozwolony zakres {lo}..{hi}"])
    return value


def _normalize(body: dict[str, Any]) -> dict[str, Any]:
    scenario = str(body.get("scenario", "single"))
    target_kind = str(body.get("target_kind", "topic"))
    source = str(body.get("source", "template"))
    issues = []
    if scenario not in SCENARIOS:
        issues.append(f"scenario: jedno z {', '.join(SCENARIOS)}")
    if target_kind not in TARGETS:
        issues.append(f"target_kind: jedno z {', '.join(TARGETS)}")
    if source not in SOURCES:
        issues.append(f"source: jedno z {', '.join(SOURCES)}")
    if not str(body.get("target", "")):
        issues.append("target: wskaż temat albo kolejkę")
    if source == "records" and not str(body.get("object", "")):
        issues.append("object: źródło „records” wymaga obiektu")
    if issues:
        raise ValidationFailed(issues)
    count = 1 if scenario == "single" else _int(body, "count", 10, 0, MAX_COUNT)
    if scenario in ("series", "burst") and count == 0:
        raise ValidationFailed(["count: seria i burst wymagają liczby komunikatów > 0"])
    return {
        "scenario": scenario,
        "target_kind": target_kind,
        "target": str(body["target"]),
        "source": source,
        "object_key": str(body.get("object", "")),
        "template_json": body.get("template")
        or ({"seq": "{{seq}}", "at": "{{now}}"} if source == "template" else "{{record}}"),
        "options_json": {
            k: body[k] for k in ("key", "headers", "routing_key", "properties") if k in body
        }
        | (
            {"expand": expand_paths(body["expand"])}
            if source == "records" and body.get("expand")
            else {}
        )
        | ({"record_ids": _record_ids(body)} if source == "records" and _record_ids(body) else {}),
        "count": count,
        "interval_ms": _int(body, "interval_ms", 1000 if scenario == "stream" else 0, 0, 3_600_000),
        "burst_size": _int(body, "burst_size", 10, 1, 10_000) if scenario == "burst" else 1,
    }


def _record_ids(body: dict[str, Any]) -> list[str]:
    """Wybrane rekordy (kolejność zachowana, bez powtórzeń); puste = wszystkie rekordy obiektu."""
    raw = body.get("record_ids") or []
    if not isinstance(raw, list):
        raise ValidationFailed(["record_ids: oczekiwana lista identyfikatorów rekordów"])
    return list(dict.fromkeys(str(x) for x in raw if str(x)))


async def _check_target(session: Any, kind: str, slug: str) -> None:
    if kind == "topic":
        await get_topic(session, slug)
    else:
        await get_queue_by_slug(session, slug)


async def start_run(session: Any, owner_id: str, body: dict[str, Any]) -> GeneratorRun:
    """Waliduje definicję, zapisuje przebieg i startuje zadanie w tle."""
    data = _normalize(body)
    await _check_target(session, data["target_kind"], data["target"])
    if data["source"] == "records":
        obj = await get_object(session, data["object_key"])
        await check_expand(session, obj, parse_expand(data["options_json"].get("expand")))
        if ids := data["options_json"].get("record_ids"):
            known = {r.id for r in await query_records(session, obj.id, {}, 10_000)}
            if missing := [i for i in ids if i not in known]:
                raise ValidationFailed([f"record_ids: nie ma rekordów {', '.join(missing)}"])
    run = GeneratorRun(owner_id=owner_id, **data)
    session.add(run)
    await session.commit()
    _stops[run.id] = asyncio.Event()
    _tasks[run.id] = asyncio.create_task(_execute(run.id))
    return run


def _schedule(run: GeneratorRun) -> list[int]:
    """Rozmiary paczek do wysłania; stream bez limitu dostaje paczki w nieskończoność."""
    if run.scenario == "burst":
        full, rest = divmod(run.count, run.burst_size)
        return [run.burst_size] * full + ([rest] if rest else [])
    return [1] * run.count


async def _payloads(session: Any, run: GeneratorRun, n: int, start: int) -> list[Any]:
    records: list[dict[str, Any]] = []
    if run.source == "records":
        obj = await get_object(session, run.object_key)
        rows = await query_records(session, obj.id, {}, 10_000)
        if ids := run.options_json.get("record_ids"):
            by_id = {r.id: r for r in rows}
            rows = [by_id[i] for i in ids if i in by_id]
        records = [{"id": r.id, **_plain(obj, r.data_json)} for r in rows]
        if not records:
            raise DomainError("generators.no_records", "Obiekt nie ma rekordów do wysłania.")
        tree = parse_expand(run.options_json.get("expand"))
        await expand_records(session, obj, records, tree)
        await present_records(session, obj, records, tree)
    out = []
    for i in range(n):
        seq = start + i + 1
        record = records[(seq - 1) % len(records)] if records else None
        out.append(render_template(run.template_json, Ctx(record=record, counter=seq)))
    return out


def _plain(obj: Any, data: dict[str, Any]) -> dict[str, Any]:
    """Pola JSON zapisane jako tekst (stare rekordy, import) idą w komunikacie jako obiekty."""
    json_keys = {f["key"] for f in obj.fields_json if f.get("type") == "json"}
    out = dict(data)
    for key in json_keys & out.keys():
        if isinstance(out[key], str):
            try:
                out[key] = json.loads(out[key])
            except ValueError:
                pass
    return out


async def _send(session: Any, run: GeneratorRun, payload: Any) -> None:
    body = payload if isinstance(payload, dict) else {"value": payload}
    source = f"generator:{run.id[:8]}"
    if run.target_kind == "topic":
        await publish_event(session, run.target, body, source=source, **_opts(run, "topic"))
    else:
        await publish_message(session, run.target, body, source=source, **_opts(run, "queue"))


def _opts(run: GeneratorRun, kind: str) -> dict[str, Any]:
    allowed = ("key", "headers") if kind == "topic" else ("headers", "routing_key", "properties")
    return {k: v for k, v in run.options_json.items() if k in allowed}


async def _execute(run_id: str) -> None:
    stop = _stops[run_id]
    async with dbmod.holder.sessionmaker() as session:
        run = await session.get(GeneratorRun, run_id)
        if run is None:
            return
        try:
            batches: Any = _schedule(run) if run.count else _forever()
            for idx, size in enumerate(batches):
                if idx and run.interval_ms:
                    try:
                        await asyncio.wait_for(stop.wait(), run.interval_ms / 1000)
                    except TimeoutError:
                        pass
                if stop.is_set():
                    break
                for payload in await _payloads(session, run, size, run.sent):
                    await _send(session, run, payload)
                    run.sent += 1
                await session.commit()
            run.status = "stopped" if stop.is_set() else "done"
        except Exception as exc:
            run.status = "failed"
            run.error = str(getattr(exc, "message", exc))
        run.finished_at = datetime.now(UTC)
        await session.commit()
        _tasks.pop(run_id, None)
        _stops.pop(run_id, None)


def _forever():
    while True:
        yield 1


async def stop_run(session: Any, run_id: str) -> GeneratorRun:
    """Zatrzymanie kooperacyjne: bieżąca paczka kończy się, liczniki zostają spójne."""
    run = await get_run(session, run_id)
    task, stop = _tasks.get(run_id), _stops.get(run_id)
    if task is not None and stop is not None:
        stop.set()
        await task
    await session.refresh(run)
    if run.status == "running":
        run.status = "stopped"
        run.finished_at = datetime.now(UTC)
        await session.commit()
    return run


async def get_run(session: Any, run_id: str) -> GeneratorRun:
    run = await session.get(GeneratorRun, run_id)
    if run is None:
        raise DomainError("generators.not_found", "Nie ma takiego przebiegu.", status=404)
    await session.refresh(run)
    return run


async def list_runs(session: Any, target: str = "", limit: int = 50) -> list[GeneratorRun]:
    stmt = select(GeneratorRun).order_by(GeneratorRun.started_at.desc()).limit(limit)
    if target:
        stmt = stmt.where(GeneratorRun.target == target)
    return list(await session.scalars(stmt))


async def wait_run(run_id: str, timeout: float = 10.0) -> None:
    """Czeka na zakończenie zadania (testy, tryb synchroniczny API)."""
    task = _tasks.get(run_id)
    if task is not None:
        await asyncio.wait_for(asyncio.shield(task), timeout)
