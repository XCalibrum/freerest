"""Narzędzia z własną logiką: pliki rozmowy, rekordy hurtem, import z załącznika, wywołanie mocka."""

import csv
import io
import json
from typing import Any
from urllib.parse import quote

from app.core.errors import DomainError, ValidationFailed
from modules.agent import files
from modules.agent.formats import FORMATS
from modules.agent.toolset.spec import ToolContext, ToolResult

MAX_RECORDS = 5000
MAX_REJECTED = 20
READ_LIMIT = 20_000
READ_MAX = 40_000


async def describe_format(_: ToolContext, args: dict[str, Any]) -> ToolResult:
    kind = str(args.get("kind", ""))
    if kind not in FORMATS:
        raise ValidationFailed([f"kind: jedno z {', '.join(FORMATS)}"])
    return ToolResult(200, FORMATS[kind])


async def list_attachments(ctx: ToolContext, _: dict[str, Any]) -> ToolResult:
    if not ctx.files_dir.is_dir():
        return ToolResult(200, [])
    return ToolResult(
        200,
        [
            {"name": p.name, "size": p.stat().st_size}
            for p in sorted(ctx.files_dir.iterdir())
            if p.is_file()
        ],
    )


async def read_attachment(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
    content = files.read_text(ctx.files_dir, str(args.get("name", "")))
    start = max(0, int(args.get("offset") or 0))
    size = min(max(1, int(args.get("limit") or READ_LIMIT)), READ_MAX)
    part = content[start : start + size]
    end = start + len(part)
    return ToolResult(
        200,
        {"text": part, "total": len(content), "next_offset": end if end < len(content) else None},
    )


async def import_definition(ctx: ToolContext, args: dict[str, Any], *, save: bool) -> ToolResult:
    body = {k: v for k, v in args.items() if k in ("definition", "system", "name")}
    if args.get("file"):
        body["definition"] = files.read_text(ctx.files_dir, str(args["file"]))
    if not body.get("definition"):
        raise ValidationFailed(["podaj definition albo file"])
    return await ctx.api.call(
        "POST", "/api/openapi/import" if save else "/api/openapi/preview", json_body=body
    )


async def import_package(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
    package = args.get("package")
    if args.get("file"):
        package = _json(files.read_text(ctx.files_dir, str(args["file"])), str(args["file"]))
    if not isinstance(package, dict) or not package:
        raise ValidationFailed(["podaj package albo file z obiektem JSON"])
    return await ctx.api.call("POST", "/api/packages/import", json_body=package)


async def list_records(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
    filters = args.get("filters") if isinstance(args.get("filters"), dict) else {}
    query = {**filters, **{k: args[k] for k in ("q", "expand", "limit", "offset") if k in args}}
    return await ctx.api.call(
        "GET", f"/api/objects/{quote(str(args['object_key']), safe='')}/records", query=query
    )


async def create_records(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
    records = args.get("records") or []
    if args.get("file"):
        name = str(args["file"])
        columns = args.get("columns") if isinstance(args.get("columns"), dict) else {}
        records = [_renamed(r, columns) for r in _table(files.read_text(ctx.files_dir, name), name)]
    if (
        not isinstance(records, list)
        or not records
        or not all(isinstance(r, dict) for r in records)
    ):
        raise ValidationFailed(["podaj records (listę obiektów) albo file"])
    if len(records) > MAX_RECORDS:
        raise ValidationFailed([f"najwyżej {MAX_RECORDS} rekordów na raz"])
    path = f"/api/objects/{quote(str(args['object_key']), safe='')}/records"
    created: list[Any] = []
    rejected: list[dict[str, Any]] = []
    for index, record in enumerate(records):
        result = await ctx.api.call("POST", path, json_body=record)
        if not result.is_error:
            created.append((result.body or {}).get("id"))
            continue
        if result.status == 404:  # nie ma obiektu: reszta da to samo
            return result
        rejected.append({"index": index, "error": (result.body or {}).get("error", result.body)})
    summary = {
        "created": len(created),
        "ids": created[:100],
        "rejected": len(rejected),
        "errors": rejected[:MAX_REJECTED],
    }
    return ToolResult(200 if created else 400, summary)


async def call_mock(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
    """Żądanie takie, jakie wysłałaby testowana aplikacja (te same awarie, walidacja i publikacje)."""
    kind = str(args.get("kind", "rest"))
    prefix = {"rest": "/mock", "soap": "/soap", "connector": "/connect"}.get(kind)
    if prefix is None:
        raise ValidationFailed(["kind: rest, soap albo connector"])
    base = f"{prefix}/{quote(str(args['system']), safe='')}/{quote(str(args['service']), safe='')}"
    headers = {str(k): str(v) for k, v in (args.get("headers") or {}).items()}
    if kind == "soap":
        result = await ctx.api.call(
            "POST",
            base,
            text=str(args.get("xml") or ""),
            headers={"content-type": "text/xml; charset=utf-8", **headers},
        )
    else:
        path = str(args.get("path") or "").strip()
        if any(part == ".." for part in path.split("/")):
            raise ValidationFailed(["path: ścieżka mocka bez „..”"])
        tail = "/" + quote(path.lstrip("/"), safe="/") if path.strip("/") else ""
        result = await ctx.api.call(
            str(args.get("method") or "GET").upper(),
            base + tail,
            query=args.get("query") or None,
            json_body=args.get("body"),
            headers=headers,
        )
    # błąd mocka to poprawny wynik próby, nie błąd narzędzia: agent ma zobaczyć status
    note = "Mock zerwał połączenie." if result.status == 0 else None
    return ToolResult(
        200, {"status": result.status, "body": result.body, **({"note": note} if note else {})}
    )


def _json(content: str, name: str) -> Any:
    try:
        return json.loads(content)
    except ValueError as exc:
        raise DomainError("agent.bad_json", f"„{name}” nie jest poprawnym JSON.") from exc


def _table(content: str, name: str) -> list[Any]:
    """Rekordy z pliku: tablica JSON albo CSV (separator rozpoznany z nagłówka)."""
    if content.lstrip()[:1] in ("[", "{"):
        data = _json(content, name)
        return data if isinstance(data, list) else [data]
    head = content.split("\n", 1)[0]
    delimiter = max(";,\t|", key=head.count)
    rows = csv.DictReader(io.StringIO(content), delimiter=delimiter)
    return [{k.strip(): v for k, v in row.items() if k and v not in (None, "")} for row in rows]


def _renamed(record: Any, columns: dict[str, Any]) -> Any:
    if not columns or not isinstance(record, dict):
        return record
    return {str(columns[k]): v for k, v in record.items() if k in columns}
