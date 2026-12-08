"""Potok operacji łącznika: operacja B → połączenie → mapping żądania → operacja C (z ponowieniami) →
mapping odpowiedzi albo mapowanie błędu C na błąd B → zapis przebiegu (z maskowaniem).
Jedno wejście dla REST, SOAP, tematów, kolejek i testera."""

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from app.core.errors import DomainError
from app.core.redaction import redact
from modules.connectors import errors, xml_mapping
from modules.connectors.calls import call_target, credential_for
from modules.connectors.models import ConnectorDef, ConnectorRun
from modules.connectors.service import exposed_services, record_run
from modules.connectors.spec import operations, target_config
from modules.connectors.targets import system_of
from modules.connectors.transports import SECRET_HEADERS, TargetResult
from modules.mapping import MappingError, XsltError, apply_mapping, mapped_targets, mask_xml


@dataclass
class Outbound:
    """Odpowiedź dla A: status, ciało, rodzaj wyniku C i kroki przebiegu."""

    status: int
    body: Any
    outcome: str
    code: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    steps: list[dict[str, Any]] = field(default_factory=list)
    run_id: str = ""
    correlation_id: str = ""

    @property
    def ok(self) -> bool:
        return self.outcome == "ok"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "body": self.body,
            "outcome": self.outcome,
            "code": self.code,
            "headers": self.headers,
            "steps": self.steps,
            "run_id": self.run_id,
            "correlation_id": self.correlation_id,
        }


def _error(code: str, message: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": message}}


def _fail(status: int, code: str, message: str, outcome: str) -> Outbound:
    return Outbound(status, _error(code, message), outcome, code)


def _last(path: str) -> str:
    return path.replace("[]", "").rsplit(".", 1)[-1]


def masked_keys(conn: ConnectorDef, op_id: str) -> set[str]:
    """Pola maskowane operacji B i C połączenia; pole celu ze źródła maskowanego też jest maskowane."""
    route = next((r for r in conn.routes or [] if r.get("exposed_op") == op_id), {})
    keys: set[str] = set()
    for services, ref in (
        (exposed_services(conn), op_id),
        ((conn.target or {}).get("services") or [], route.get("target_op", "")),
    ):
        found = operations(services).get(ref)
        if found:
            keys |= set(found[1].get("masked") or [])
    for rules in (route.get("request_mapping"), route.get("response_mapping")):
        for _, rule in mapped_targets(rules or []):
            source, target = rule.get("source"), str(rule.get("target") or "")
            if isinstance(source, str) and target and _last(source) in keys:
                keys.add(_last(target))
    return keys


def _mask_xml_strings(data: Any, keys: set[str]) -> Any:
    """`redact` widzi tylko pola JSON: koperty i wyniki XSLT maskujemy po nazwach elementów."""
    if isinstance(data, dict):
        return {k: _mask_xml_strings(v, keys) for k, v in data.items()}
    if isinstance(data, list):
        return [_mask_xml_strings(v, keys) for v in data]
    return mask_xml(data, keys) if isinstance(data, str) else data


def _hide_inbound(inbound: dict[str, Any], svc: dict[str, Any]) -> dict[str, Any]:
    secret = set(SECRET_HEADERS)
    auth = svc.get("auth") or {}
    if auth.get("header"):
        secret.add(str(auth["header"]).lower())
    headers = {
        k: ("***" if k.lower() in secret else v) for k, v in (inbound.get("header") or {}).items()
    }
    return {**inbound, "header": headers}


def _target_step(attempt: int, result: TargetResult) -> dict[str, Any]:
    return {
        "step": "target",
        "attempt": attempt,
        "request": result.request,
        "outcome": result.outcome,
        "status": result.status,
        "body": result.body,
        "fault": result.fault,
        "message": result.message,
        "duration_ms": result.duration_ms,
    }


async def run_operation(
    session: Any,
    conn: ConnectorDef,
    op_id: str,
    inbound: dict[str, Any],
    *,
    source: str = "rest",
    correlation_id: str = "",
) -> Outbound:
    """Wykonuje operację B i zapisuje przebieg. Nigdy nie rzuca błędem C: wynik zawsze jako ``Outbound``."""
    started = time.monotonic()
    cid = correlation_id or uuid.uuid4().hex
    svc, _ = operations(exposed_services(conn)).get(op_id, ({}, {}))
    steps: list[dict[str, Any]] = [{"step": "input", "data": _hide_inbound(inbound, svc)}]
    ctx: dict[str, Any] = {
        "request": inbound,
        "vars": {},
        "correlation_id": cid,
        "connector": conn.slug,
    }
    out = await _pipeline(session, conn, op_id, inbound, ctx, steps)
    out.correlation_id = cid
    steps.append({"step": "output", "status": out.status, "body": out.body})
    keys = masked_keys(conn, op_id)
    out.steps = _mask_xml_strings(redact(steps, keys), keys)
    run = ConnectorRun(
        operation=op_id,
        status="ok" if out.ok else "error",
        outcome=out.outcome,
        http_status=out.status,
        correlation_id=cid,
        source=source,
        steps=out.steps,
        duration_ms=int((time.monotonic() - started) * 1000),
    )
    out.run_id = (await record_run(session, conn, run)).id
    return out


def _request_payload(
    route: dict[str, Any], inbound: dict[str, Any], ctx: dict[str, Any]
) -> dict[str, Any]:
    """`{body, path, query}` dla C. Bez reguł: ciało, parametry ścieżki i query przechodzą bez zmian."""
    rules = route.get("request_mapping") or []
    if not rules:
        return {
            "body": inbound.get("body"),
            "path": dict(inbound.get("path") or {}),
            "query": dict(inbound.get("query") or {}),
        }
    out = apply_mapping(rules, ctx)
    return out if isinstance(out, dict) else {"body": out}


async def _pipeline(
    session: Any,
    conn: ConnectorDef,
    op_id: str,
    inbound: dict[str, Any],
    ctx: dict[str, Any],
    steps: list[dict[str, Any]],
) -> Outbound:
    if not conn.enabled:
        return _fail(
            503, "connector.disabled", f"Łącznik „{conn.name}” jest wyłączony.", "disabled"
        )
    route = next((r for r in conn.routes or [] if r.get("exposed_op") == op_id), None)
    ex = operations(exposed_services(conn)).get(op_id)
    tg = operations((conn.target or {}).get("services") or []).get(
        (route or {}).get("target_op", "")
    )
    if route is None or ex is None or tg is None:
        return _fail(
            501,
            "connector.no_route",
            "Operacja nie jest połączona z systemem docelowym.",
            "no_route",
        )
    ex_svc, ex_op = ex
    tg_svc, tg_op = tg
    sheet = (route.get("request_xslt") or {}).get("content")
    try:
        if sheet:
            source = xml_mapping.request_source(ex_svc, ex_op, inbound)
            mapped = xml_mapping.apply_request(sheet, source, tg_svc["kind"])
        else:
            mapped = _request_payload(route, inbound, ctx)
    except (MappingError, XsltError) as exc:
        steps.append({"step": "request_mapping", "error": str(exc)})
        return _fail(500, "connector.mapping_failed", f"Mapping żądania: {exc}", "mapping_failed")
    steps.append({"step": "request_mapping", "payload": mapped})
    ctx["target"] = {"path": mapped.get("path") or {}, "query": mapped.get("query") or {}}
    system = system_of(conn.target, tg_svc)
    try:
        cred = await credential_for(session, conn, system)
    except DomainError as exc:
        return _fail(502, "connector.credential", exc.message, "credential")
    target = target_config(tg_svc, tg_op, system)
    attempt = 0
    while True:
        attempt += 1
        result = await call_target(session, conn, target, mapped.get("body"), ctx, cred)
        steps.append(_target_step(attempt, result))
        if result.outcome == "ok":
            break
        source, entry = errors.find_entry(route, errors.classify(result, tg_op.get("errors") or []))
        retry = (entry or {}).get("retry") or {}
        if attempt > int(retry.get("count") or 0):
            steps.append(
                {
                    "step": "error_mapping",
                    "source": source,
                    "target": (entry or {}).get("target", ""),
                }
            )
            try:
                reply = errors.respond(entry, ex_op.get("errors") or [], result, ctx)
            except MappingError as exc:
                return _fail(
                    502, "connector.mapping_failed", f"Mapping błędu: {exc}", "mapping_failed"
                )
            return Outbound(reply.status, reply.body, result.outcome, reply.code, reply.headers)
        await asyncio.sleep(int(retry.get("backoff_ms") or 0) * attempt / 1000)
    rctx = {
        **ctx,
        "response": {"status": result.status, "headers": result.headers, "body": result.body},
    }
    rules = route.get("response_mapping") or []
    sheet = (route.get("response_xslt") or {}).get("content")
    try:
        if sheet:
            source = xml_mapping.response_source(tg_svc, tg_op, result.body, result.raw)
            body = xml_mapping.apply_response(sheet, source, ex_svc["kind"])
        else:
            body = apply_mapping(rules, rctx) if rules else result.body
    except (MappingError, XsltError) as exc:
        steps.append({"step": "response_mapping", "error": str(exc)})
        return _fail(
            502, "connector.mapping_failed", f"Mapping odpowiedzi: {exc}", "mapping_failed"
        )
    status = result.status if 200 <= result.status < 300 else 200
    return Outbound(status, body, "ok")
