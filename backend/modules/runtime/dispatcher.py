"""Dyspozytor żądań do mocków: kolejność awarii, auth, walidacja, reguły, binding, eventy."""

import asyncio
import copy
import json
from typing import Any

from app.core.errors import DomainError
from modules.events import publish_event
from modules.objects import ObjectRecord, parse_expand
from modules.queues import publish_message
from modules.runtime.aggregates import publish_aggregates
from modules.runtime.behavior import expand_items, run_behavior
from modules.runtime.faults import Fault, apply_wait, effective, endpoint_fault
from modules.runtime.interp import Ctx, eval_pred, match_path, parse_delay_seconds, render_template
from modules.runtime.respond import (
    _all_masked_keys,
    _error_body,
    _finish,
    _mock_error,
    render_error_text,
)
from modules.runtime.webhook import deliver
from modules.soap import parse_envelope, render_fault, render_success, use_version_of
from modules.systems import get_service_by_slug, list_endpoints


async def handle_mock(
    session: Any,
    *,
    is_soap: bool,
    system_slug: str,
    service_slug: str,
    method: str,
    path: str,
    query: dict[str, str],
    headers: dict[str, str],
    body_text: str,
) -> tuple[int, Any, str]:
    """Pełny łańcuch obsługi. Zwraca (status, ciało, typ treści) bez rzucania wyjątków."""
    if is_soap:
        use_version_of(body_text)
    try:
        return await _handle(
            session,
            is_soap=is_soap,
            system_slug=system_slug,
            service_slug=service_slug,
            method=method,
            path=path,
            query=query,
            headers=headers,
            body_text=body_text,
        )
    except DomainError as exc:
        if is_soap:
            return exc.status, render_fault(exc.code, exc.message), "xml"
        return exc.status, exc.to_body(), "json"


async def _publish_ctx(session: Any, spec: dict[str, Any], ctx: Ctx) -> Ctx:
    """Kontekst ładunku publikacji: rekord wzbogacony o relacje z `publish.expand`
    (domyślnie pusto — ładunek jak dotąd). Odpowiedź mocka się nie zmienia."""
    publish = spec.get("publish") or {}
    tree = parse_expand(publish.get("expand") or [])
    obj_key = str((spec.get("behavior") or {}).get("object", ""))
    if not tree or not obj_key:
        return ctx
    if ctx.rec_id:
        # odpowiedź nie niesie wewnętrznego `id` (obiekt z identyfikatorem) — rekord do rozwinięcia z magazynu
        stored = await session.get(ObjectRecord, ctx.rec_id)
        if stored is None:
            return ctx
        record = {"id": stored.id, **stored.data_json}
    elif isinstance(ctx.record, dict) and ctx.record.get("id"):
        record = copy.deepcopy(ctx.record)
    else:
        return ctx
    try:
        # gałąź, której relacja zniknęła po zapisaniu spec, pomijamy — reszta wzbogacenia zostaje
        await expand_items(session, obj_key, [record], tree, strict=False)
    except DomainError:
        return ctx  # obiekt zniknął — komunikat bez wzbogacenia
    return Ctx(
        values=ctx.values, record=record, counter=ctx.counter, rec_id=ctx.rec_id, ident=ctx.ident
    )


def _path_score(template: str, concrete: str) -> tuple[int, int]:
    """Konkretniejsza ścieżka wygrywa: najpierw dokładna liczba segmentów (bez chłonięcia
    ogona w złożony identyfikator), potem więcej stałych segmentów. `/order/{id}/client`
    bije więc `/order/{id}` dla `/order/o1/client`, a `/order/active` bije `/order/{id}`."""
    t_segs = [s for s in template.split("/") if s]
    c_segs = [s for s in concrete.split("/") if s]
    literal = sum(1 for s in t_segs if not (s.startswith("{") and s.endswith("}")))
    return (int(len(t_segs) == len(c_segs)), literal)


async def _handle(
    session: Any,
    *,
    is_soap: bool,
    system_slug: str,
    service_slug: str,
    method: str,
    path: str,
    query: dict[str, str],
    headers: dict[str, str],
    body_text: str,
) -> tuple[int, Any, str]:
    service = await get_service_by_slug(session, system_slug, service_slug)

    # 1. awaria usługi (W5): ma pierwszeństwo przed wszystkim
    fault = effective(service, None)
    if fault is not None and fault.mode != "slow":
        return await _fault_reply(session, service, method, path, fault, "")
    if fault is not None:
        await apply_wait(fault)

    # 2. zepsuta autoryzacja
    if service.auth_fault_enabled:
        body = (
            render_fault(service.auth_fault_code, service.auth_fault_message)
            if service.type == "soap"
            else _error_body(service.auth_fault_code, service.auth_fault_message)
        )
        return service.auth_fault_status, body, "xml" if service.type == "soap" else "json"

    # 3. dobór endpointu
    endpoints = await list_endpoints(session, service.id)
    endpoint = None
    operation = ""
    params: dict[str, str] = {}
    best: tuple[int, int] | None = None
    for ep in endpoints:
        if ep.method != method.upper():
            continue
        if service.type == "soap":
            continue  # SOAP dopasowywany po nazwie operacji poniżej
        m = match_path(ep.path, path)
        if m is None:
            continue
        score = _path_score(ep.path, path)
        if best is None or score > best:
            params, endpoint, best = m, ep, score
    if service.type == "soap":
        try:
            operation, payload = parse_envelope(body_text) if body_text else ("", {})
        except (ValueError, SyntaxError):
            # ParseError to SyntaxError, błędne XML to nie 500: zwracamy Fault
            # zła koperta to odpowiedź SOAP z Fault, nie surowe 500 i nie JSON
            return await _finish(
                session,
                service,
                "POST",
                path,
                400,
                render_fault("soap.bad_envelope", "Koperta SOAP jest niepoprawna."),
                endpoint_id="",
            )
        for ep in endpoints:
            if ep.path == operation:
                endpoint = ep
                params = {}
                body_text = json.dumps(payload, ensure_ascii=False)
                break
        method = "POST"
    if endpoint is None:
        return await _finish(
            session,
            service,
            method,
            path,
            404,
            _mock_error(is_soap, "service.endpoint_not_found", "Endpoint nie istnieje."),
            endpoint_id="",
        )

    spec: dict[str, Any] = endpoint.spec_json
    ep_fault = endpoint_fault(spec) if fault is None else None
    if ep_fault is not None and ep_fault.mode != "slow":
        return await _fault_reply(session, service, method, path, ep_fault, endpoint.id)
    if ep_fault is not None:
        await apply_wait(ep_fault)

    # 4. delay endpointu wygrywa z delay usługi
    delay_spec = str(spec.get("delay", "") or service.delay)
    if delay_spec:
        await asyncio.sleep(parse_delay_seconds(delay_spec))

    # 5. licznik ządań i reguła „co n-ty”
    service.counter += 1
    await session.commit()
    ctx = Ctx(
        values={"path": params, "query": dict(query), "header": dict(headers), "body": {}},
        counter=service.counter,
    )
    every = spec.get("every_nth")
    if every and service.counter % int(every.get("n", 1)) == 0:
        return await _finish(
            session,
            service,
            method,
            path,
            int(every.get("status", 429)),
            _mock_error(
                is_soap,
                str(every.get("code", "service.rate_limited")),
                str(every.get("message", "Limit żądań przekroczony.")),
            ),
            endpoint_id=endpoint.id,
        )

    # 6. ciało żądania
    if body_text:
        if service.type == "soap":
            ctx.values["body"] = json.loads(body_text) if isinstance(body_text, str) else body_text
        else:
            try:
                parsed = json.loads(body_text)
                ctx.values["body"] = parsed if isinstance(parsed, dict) else {"value": parsed}
            except json.JSONDecodeError:
                return await _finish(
                    session,
                    service,
                    method,
                    path,
                    400,
                    _mock_error(is_soap, "service.bad_json", "Ciało nie jest poprawnym JSON."),
                    endpoint_id=endpoint.id,
                )

    # 7. autoryzacja: literalne porównanie nagłówka
    auth = spec.get("auth") or {}
    if auth:
        actual = headers.get(str(auth.get("header", "")).lower())
        if actual != auth.get("expected"):
            return await _finish(
                session,
                service,
                method,
                path,
                int(auth.get("fail_status", 401)),
                _mock_error(
                    is_soap,
                    str(auth.get("fail_code", "auth.denied")),
                    str(auth.get("fail_message", "Brak dostępu.")),
                ),
                endpoint_id=endpoint.id,
            )

    # 8. walidacja parametrów
    issues: list[str] = []
    for p in spec.get("params", []):
        src = p.get("in", "query")
        present = ctx.values.get(src, {}) and _has(ctx.values.get(src, {}), p.get("name", ""))
        if p.get("required") and not present:
            issues.append(f"brak parametru: {p.get('name')}")
    if issues:
        return await _finish(
            session,
            service,
            method,
            path,
            400,
            render_fault("app.validation", "; ".join(issues))
            if is_soap
            else _error_body("app.validation", "Dane nie przeszły walidacji.", issues),
            endpoint_id=endpoint.id,
        )

    # 9. reguły negatywne (w kolejności); mogą zwrócić własne ciało JSON
    for rule in spec.get("negatives", []):
        if await eval_pred(
            rule.get("when", {"op": "present", "field": "", "src": "body"}), ctx, session
        ):
            message = str(render_template(rule.get("message", "Odmowa."), ctx))
            code = str(rule.get("code", "service.denied"))
            rule_status = int(rule.get("status", 400))
            with_body = rule.get("body") is not None
            if with_body:
                body = render_template(rule["body"], ctx)
            else:
                body = _error_body(code, message)
            if is_soap:
                # reguła z własnym ciałem i statusem 2xx to decyzja biznesowa —
                # koperta sukcesu z tym ciałem; prawdziwy błąd (bez ciała) to Fault
                body = (
                    render_success(str(operation), body)
                    if with_body and rule_status < 400
                    else render_fault(code, message)
                )
            return await _finish(
                session,
                service,
                method,
                path,
                rule_status,
                body,
                endpoint_id=endpoint.id,
            )

    # 10. zachowanie na sukcesie i szablon odpowiedzi
    try:
        ctx.record = await run_behavior(session, spec.get("behavior"), ctx)
    except DomainError as exc:
        return await _finish(
            session,
            service,
            method,
            path,
            exc.status,
            render_fault(exc.code, exc.message) if is_soap else exc.to_body(),
            endpoint_id=endpoint.id,
        )
    success = spec.get("success", {})
    status = int(success.get("status", 200))
    body = render_template(success.get("body", {}), ctx)
    if is_soap:
        body = render_success(str(operation), body)
    publish = spec.get("publish")
    if publish:
        payload = render_template(
            publish.get("payload", {}), await _publish_ctx(session, spec, ctx)
        )
        key = render_template(publish.get("key"), ctx) if publish.get("key") else None
        headers = render_template(publish.get("headers") or {}, ctx)
        if publish.get("topic"):
            await publish_event(
                session,
                str(publish.get("topic")),
                payload,
                source=endpoint.id,
                key=str(key) if key is not None else None,
                headers=headers,
            )
        if publish.get("queue"):
            await publish_message(
                session,
                str(publish.get("queue")),
                payload,
                source=endpoint.id,
                masked=await _all_masked_keys(session),
                headers=headers or None,
            )
        if isinstance(publish.get("webhook"), dict):
            hook = render_template(publish["webhook"], ctx)
            await deliver(session, system_slug, hook, payload)
    own = publish and (publish.get("topic") or publish.get("queue"))
    await publish_aggregates(
        session,
        system_slug,
        ctx.changes,
        source=endpoint.id,
        published_id=ctx.rec_id if own else None,
    )
    return await _finish(session, service, method, path, status, body, endpoint_id=endpoint.id)


async def _fault_reply(
    session: Any, service: Any, method: str, path: str, fault: Fault, endpoint_id: str
) -> tuple[int, Any, str]:
    """Odpowiedź awarii: zerwanie połączenia, timeout po czekaniu albo błąd z ciałem."""
    await apply_wait(fault)
    if fault.mode == "reset":
        await _finish(
            session, service, method, path, 0, {"fault": "reset"}, endpoint_id=endpoint_id
        )
        return 0, None, "drop"
    custom = fault.body.strip()
    if custom and (service.type != "soap" or custom.startswith("<")):
        # własne ciało odpowiedzi (np. tryb „błędny request”): JSON z bindingami albo koperta XML
        body: Any = render_error_text(custom, fault.status, fault.code, fault.message, [])
    elif service.type == "soap":
        body = render_fault(fault.code, fault.message, server=fault.status >= 500)
    else:
        body = _error_body(fault.code, fault.message)
    return await _finish(
        session, service, method, path, fault.status, body, endpoint_id=endpoint_id
    )


def _has(data: Any, key: str) -> bool:
    return isinstance(data, dict) and data.get(key) not in (None, "")
