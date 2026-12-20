"""Łączniki: tworzenie, zmiana, walidacja przy zapisie, przebiegi i adresy wystawienia."""

from typing import Any

from sqlalchemy import delete, func, select

from app.core.config import advertised_host, get_settings
from app.core.errors import DomainError, ValidationFailed
from app.core.text import slugify
from modules.connectors import shapes
from modules.connectors.models import ConnectorDef, ConnectorRun, SaferEntry
from modules.connectors.spec import (
    label,
    normalize_routes,
    normalize_services,
    normalize_target,
    operations,
)
from modules.connectors.targets import upgrade_target
from modules.credentials import Credential
from modules.identity import ADMIN_ID
from modules.mapping import coverage, schema_tree

RUNS_KEPT = 500
_EDITABLE = (
    "name",
    "description",
    "folder",
    "enabled",
    "mcp_enabled",
    "mcp_excluded",
    "exposed",
    "target",
    "routes",
    "timeout_ms",
    "safer",
)
SAFER_DEFAULTS: dict[str, Any] = {"enabled": False, "retry_interval_s": 60, "max_attempts": 5}


def safer_settings(conn: ConnectorDef) -> dict[str, Any]:
    """Ustawienia „safera” z wartościami domyślnymi."""
    return {**SAFER_DEFAULTS, **(conn.safer or {})}


def _validate_safer(raw: Any, base: dict[str, Any], issues: list[str]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        issues.append("safer: obiekt {enabled, retry_interval_s, max_attempts}")
        return dict(SAFER_DEFAULTS)
    out = {**base, "enabled": bool(raw.get("enabled", base["enabled"]))}
    for key, low, high in (("retry_interval_s", 1, 86_400), ("max_attempts", 1, 1000)):
        try:
            out[key] = int(raw.get(key, base[key]))
        except (TypeError, ValueError):
            issues.append(f"safer.{key}: liczba całkowita")
            continue
        if not low <= out[key] <= high:
            issues.append(f"safer.{key}: od {low} do {high}")
    return out


async def get(session: Any, ref: str) -> ConnectorDef:
    conn = await session.get(ConnectorDef, ref)
    if conn is None:
        conn = await session.scalar(select(ConnectorDef).where(ConnectorDef.slug == ref))
    if conn is None:
        raise DomainError("connectors.not_found", f"Łącznik „{ref}” nie istnieje.", 404)
    return conn


async def list_all(session: Any) -> list[ConnectorDef]:
    return list(await session.scalars(select(ConnectorDef).order_by(func.lower(ConnectorDef.name))))


def exposed_services(conn: ConnectorDef) -> list[dict[str, Any]]:
    return (conn.exposed or {}).get("services") or []


def target_services(conn: ConnectorDef) -> list[dict[str, Any]]:
    return (conn.target or {}).get("services") or []


def warnings(conn: ConnectorDef) -> list[dict[str, str]]:
    """Pokrycie mappingów połączeń i operacje B bez połączenia (ostrzeżenia, nie blokują zapisu)."""
    out: list[dict[str, str]] = []
    routed = {r["exposed_op"] for r in conn.routes or []}
    for svc in exposed_services(conn):
        for op in svc.get("operations") or []:
            if op["id"] not in routed:
                out.append(
                    {
                        "code": "connector.unrouted",
                        "path": "",
                        "message": f"Operacja „{op['name']}” nie jest połączona z systemem docelowym.",
                        "operation": op["id"],
                        "mapping": "",
                    }
                )
    for route in conn.routes or []:
        for side, key in (("zadanie", "request_mapping"), ("odpowiedz", "response_mapping")):
            if route.get(key.replace("mapping", "xslt")):
                continue  # arkusz zastępuje reguły
            plan = shapes.mapping_plan(conn, route["exposed_op"], side)
            if not plan["target"] or (side == "odpowiedz" and not plan["rules"]):
                continue
            for issue in coverage(plan["rules"], schema_tree(plan["target"])):
                out.append({**issue, "operation": route["exposed_op"], "mapping": key})
    return out


async def _validate(session: Any, conn: ConnectorDef, raw: dict[str, Any]) -> None:
    issues: list[str] = []
    exposed = normalize_services(
        (raw.get("exposed", conn.exposed) or {}).get("services"), "exposed", issues
    )
    target = normalize_target(raw.get("target", conn.target), issues)
    conn.exposed = {"services": exposed}
    conn.target = target
    conn.routes = normalize_routes(
        raw.get("routes", conn.routes), exposed, target["services"], issues
    )
    try:
        conn.timeout_ms = int(raw.get("timeout_ms", conn.timeout_ms))
    except (TypeError, ValueError):
        issues.append("timeout_ms: liczba milisekund")
    if not 100 <= int(conn.timeout_ms or 0) <= 120_000:
        issues.append("timeout_ms: od 100 do 120000 ms")
    if "safer" in raw:
        conn.safer = _validate_safer(raw["safer"], safer_settings(conn), issues)
    for i, system in enumerate(target["systems"]):
        cred_id = system["credential_id"]
        if cred_id and await session.get(Credential, cred_id) is None:
            issues.append(f"target.systems[{i}].credential_id: nie ma takiego poświadczenia")
    if issues:
        raise ValidationFailed(issues, "Popraw konfigurację łącznika.")


def _assign(conn: ConnectorDef, body: dict[str, Any]) -> None:
    for key in ("name", "description", "folder"):
        if key in body:
            setattr(conn, key, str(body[key] or ""))
    if "enabled" in body:
        conn.enabled = bool(body["enabled"])
    if "mcp_enabled" in body:
        conn.mcp_enabled = bool(body["mcp_enabled"])
    if "mcp_excluded" in body:
        conn.mcp_excluded = sorted({str(k) for k in body["mcp_excluded"] or []})


async def create(session: Any, body: dict[str, Any], owner_id: str = ADMIN_ID) -> ConnectorDef:
    name = str(body.get("name") or "").strip()
    slug = slugify(str(body.get("slug") or name))
    if not name or not slug:
        raise ValidationFailed(["name: nazwa łącznika musi dawać się zamienić na klucz"])
    if await session.scalar(select(ConnectorDef).where(ConnectorDef.slug == slug)) is not None:
        raise DomainError("connectors.slug_taken", f"Łącznik „{slug}” już istnieje.", 409)
    conn = ConnectorDef(
        slug=slug,
        name=name,
        owner_id=owner_id,
        exposed={"services": []},
        target={"systems": [], "services": []},
        routes=[],
        enabled=True,
        mcp_enabled=False,
        mcp_excluded=[],
        timeout_ms=10_000,
        safer=dict(SAFER_DEFAULTS),
        version=1,
    )
    _assign(conn, body)
    await _validate(session, conn, body)
    session.add(conn)
    await session.commit()
    return conn


async def update(session: Any, ref: str, body: dict[str, Any]) -> ConnectorDef:
    conn = await get(session, ref)
    _assign(conn, body)
    await _validate(session, conn, body)
    conn.version = (conn.version or 1) + 1
    await session.commit()
    return conn


async def remove(session: Any, ref: str) -> None:
    conn = await get(session, ref)
    await session.execute(delete(ConnectorRun).where(ConnectorRun.connector_id == conn.id))
    await session.execute(delete(SaferEntry).where(SaferEntry.connector_id == conn.id))
    await session.delete(conn)
    await session.commit()


async def duplicate(session: Any, ref: str, owner_id: str = ADMIN_ID) -> ConnectorDef:
    src = await get(session, ref)
    n = 2
    while await session.scalar(select(ConnectorDef).where(ConnectorDef.slug == f"{src.slug}-{n}")):
        n += 1
    body: dict[str, Any] = {key: getattr(src, key) for key in _EDITABLE}
    body |= {"name": f"{src.name} ({n})", "slug": f"{src.slug}-{n}", "enabled": False}
    body["mcp_enabled"] = False
    return await create(session, body, owner_id)


async def credential_usage(session: Any, cred_id: str) -> list[str]:
    """Port `UsageCheck` sejfu poświadczeń: które łączniki używają poświadczenia."""
    return [
        f"łącznik {c.slug}"
        for c in await list_all(session)
        if any(s.get("credential_id") == cred_id for s in upgrade_target(c.target)["systems"])
    ]


async def record_run(session: Any, conn: ConnectorDef, run: ConnectorRun) -> ConnectorRun:
    """Zapis przebiegu z retencją ostatnich ``RUNS_KEPT`` na łącznik."""
    run.connector_id = conn.id
    run.owner_id = conn.owner_id
    session.add(run)
    await session.flush()
    keep = select(ConnectorRun.id).where(ConnectorRun.connector_id == conn.id)
    keep = keep.order_by(ConnectorRun.started_at.desc()).limit(RUNS_KEPT)
    await session.execute(
        delete(ConnectorRun).where(
            ConnectorRun.connector_id == conn.id, ConnectorRun.id.not_in(keep.scalar_subquery())
        )
    )
    await session.commit()
    return run


async def list_runs(
    session: Any, ref: str, only_errors: bool = False, limit: int = 100, operation: str = ""
) -> list[ConnectorRun]:
    conn = await get(session, ref)
    stmt = select(ConnectorRun).where(ConnectorRun.connector_id == conn.id)
    if only_errors:
        stmt = stmt.where(ConnectorRun.status == "error")
    if operation:
        stmt = stmt.where(ConnectorRun.operation == operation)
    stmt = stmt.order_by(ConnectorRun.started_at.desc()).limit(max(1, min(limit, RUNS_KEPT)))
    return list(await session.scalars(stmt))


async def last_run(session: Any, conn_id: str) -> ConnectorRun | None:
    stmt = select(ConnectorRun).where(ConnectorRun.connector_id == conn_id)
    return await session.scalar(stmt.order_by(ConnectorRun.started_at.desc()).limit(1))


def address(
    conn: ConnectorDef, svc: dict[str, Any], op: dict[str, Any], api_base: str
) -> dict[str, Any]:
    """Adres operacji B do skopiowania (D31) i sposób uwierzytelnienia."""
    kind = svc["kind"]
    st = get_settings()
    host = advertised_host()
    out: dict[str, Any] = {"operation": op["id"], "kind": kind, "label": label(kind, op)}
    if kind == "rest":
        path = "" if op.get("path") == "/" else op.get("path", "")
        out |= {
            "method": op.get("method"),
            "url": f"{api_base}/connect/{conn.slug}/{svc['slug']}{path}",
        }
        if svc.get("auth"):
            out["auth"] = {
                "header": svc["auth"]["header"],
                "value": svc["auth"].get("expected", ""),
            }
    elif kind == "soap":
        out |= {
            "method": "POST",
            "url": f"{api_base}/connect-soap/{conn.slug}/{svc['slug']}",
            "soap_operation": op.get("operation"),
            "soap_version": svc.get("soap_version"),
        }
    elif kind == "kafka":
        out |= {
            "bootstrap": f"{host}:{st.kafka_port}",
            "topic": op.get("topic"),
            "reply_topic": op.get("reply_topic", ""),
        }
    else:
        out |= {
            "url": f"amqp://{st.amqp_user}:{st.amqp_password}@{host}:{st.amqp_port}/",
            "queue": op.get("queue"),
            "reply_queue": op.get("reply_queue", ""),
        }
    return out


def contract(conn: ConnectorDef, api_base: str) -> dict[str, Any]:
    """Adresy wszystkich operacji B (klucz: id operacji)."""
    return {
        "enabled": conn.enabled,
        "operations": {
            op["id"]: address(conn, svc, op, api_base)
            for op_id, (svc, op) in operations(exposed_services(conn)).items()
            if op_id
        },
    }


def to_dict(conn: ConnectorDef, last: ConnectorRun | None = None) -> dict[str, Any]:
    return {
        "id": conn.id,
        "slug": conn.slug,
        "version": conn.version,
        **{key: getattr(conn, key) for key in _EDITABLE},
        "safer": safer_settings(conn),
        "mcp_excluded": list(conn.mcp_excluded or []),
        "target": upgrade_target(conn.target),
        "warnings": warnings(conn),
        "last_run": (
            {
                "status": last.status,
                "outcome": last.outcome,
                "started_at": last.started_at.isoformat(),
            }
            if last
            else None
        ),
    }
