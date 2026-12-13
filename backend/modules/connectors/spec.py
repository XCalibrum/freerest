"""Walidacja i normalizacja łącznika: usługi i operacje B i C, połączenia. Błędy jako ``issues`` „pole: powód”.

Usługa: ``{id, slug, name, kind, ...konfiguracja rodzaju, operations[]}``. Operacja: ``{id, name, description?, ...pola
rodzaju, request, response, errors[]}``. ``request``/``response``/``errors[].body`` to przykłady JSON, z których
edytor mappingu wylicza drzewa pól (bez osobnych schematów)."""

import re
import uuid
from typing import Any
from urllib.parse import urlsplit

from app.core.text import channel_name, slugify
from modules.connectors.targets import join_url, upgrade_target
from modules.mapping import XsltError, compile_xslt

KINDS = ("rest", "soap", "kafka", "rabbit")
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "QUERY")
SOAP_VERSIONS = ("1.1", "1.2")
TECHNICAL = ("timeout", "connection", "other")
_HEADER = re.compile(r"^[A-Za-z0-9-]{1,64}$")
_PARAM = re.compile(r"\{([^}/]+)\}")
_STATUS_SPEC = re.compile(r"^(\d{3}|[1-5]xx|\d{3}-\d{3})(,\s*(\d{3}|[1-5]xx|\d{3}-\d{3}))*$")


def new_id() -> str:
    return uuid.uuid4().hex[:10]


def _str(cfg: dict[str, Any], key: str, default: str = "") -> str:
    value = cfg.get(key, default)
    return default if value is None else str(value).strip()


def _dict(cfg: dict[str, Any], key: str, issues: list[str], where: str) -> dict[str, str]:
    value = cfg.get(key) or {}
    if not isinstance(value, dict):
        issues.append(f"{where}.{key}: oczekiwano obiektu nazwa → wartość")
        return {}
    return {str(k): str(v) for k, v in value.items()}


def _names(cfg: dict[str, Any], key: str) -> list[str]:
    value = cfg.get(key) or []
    if isinstance(value, str):
        value = value.split(",")
    return [str(v).strip() for v in value if str(v).strip()] if isinstance(value, list) else []


def _path(raw: str) -> str:
    return "/" + raw.strip().strip("/") if raw.strip() else "/"


def path_params(path: str) -> list[str]:
    return _PARAM.findall(path or "")


def path_signature(path: str) -> str:
    """`/customers/{id}` i `/customers/{customerId}` to ta sama ścieżka."""
    return _PARAM.sub("{}", path.rstrip("/") or "/")


def _service_url(cfg: dict[str, Any], key: str, base: str, issues: list[str], where: str) -> str:
    """Adres usługi C: pełny, albo pusty/względny, gdy adres daje system docelowy."""
    own = _str(cfg, key)
    parts = urlsplit(join_url(base, own))
    if parts.scheme not in ("http", "https") or not parts.hostname:
        issues.append(f"{where}.{key}: adres http:// albo https:// (tu albo w systemie docelowym)")
    return own.rstrip("/")


def _correlation(cfg: dict[str, Any], issues: list[str], where: str) -> dict[str, str]:
    corr = cfg.get("correlation") or {"header": "correlation_id"}
    if not isinstance(corr, dict) or not (corr.get("header") or corr.get("field")):
        issues.append(f"{where}.correlation: podaj nagłówek albo pole korelacji")
        return {"header": "correlation_id"}
    return {k: str(v) for k, v in corr.items() if k in ("header", "field") and v}


def _errors(raw: Any, side: str, issues: list[str], where: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i, err in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(err, dict):
            continue
        status = _str(err, "status")
        name = _str(err, "name") or f"Błąd {status or i + 1}"
        if side == "exposed":
            try:
                code = int(status or 500)
            except ValueError:
                code = 0
            if not 100 <= code <= 599:
                issues.append(f"{where}.errors[{i}].status: kod HTTP 100–599")
            status = str(code)
        elif status and not _STATUS_SPEC.match(status.lower()):
            issues.append(f"{where}.errors[{i}].status: np. 404, 4xx albo 500-503")
        entry = {
            "id": _str(err, "id") or new_id(),
            "name": name,
            "status": status,
            "body": err.get("body"),
        }
        if side == "target" and _str(err, "fault_code"):
            entry["fault_code"] = _str(err, "fault_code")  # SOAP: kod z soap:Fault
        out.append(entry)
    return out


def _operation(
    kind: str, side: str, raw: dict[str, Any], issues: list[str], where: str
) -> dict[str, Any]:
    op: dict[str, Any] = {"id": _str(raw, "id") or new_id(), "name": _str(raw, "name")}
    if _str(raw, "description"):  # do czego służy operacja: także opis narzędzia MCP
        op["description"] = _str(raw, "description")
    if kind == "rest":
        method = _str(raw, "method", "POST").upper()
        if method not in METHODS:
            issues.append(f"{where}.method: dozwolone {', '.join(METHODS)}")
        op |= {"method": method, "path": _path(_str(raw, "path")), "query": _names(raw, "query")}
    elif kind == "soap":
        operation = _str(raw, "operation") or re.sub(r"\W", "", op["name"])
        if not operation:
            issues.append(f"{where}.operation: podaj nazwę operacji SOAP")
        op["operation"] = operation
        if side == "target":
            op["action"] = _str(raw, "action")
    elif side == "exposed":
        key, reply = ("topic", "reply_topic") if kind == "kafka" else ("queue", "reply_queue")
        channel = channel_name(_str(raw, key))
        if not channel:
            issues.append(
                f"{where}.{key}: podaj {'temat' if kind == 'kafka' else 'kolejkę'} wejściowy"
            )
        op |= {key: channel, reply: channel_name(_str(raw, reply))}
    elif kind == "kafka":
        topic = channel_name(_str(raw, "topic"))
        if not topic:
            issues.append(f"{where}.topic: podaj temat")
        op |= {
            "topic": topic,
            "key": _str(raw, "key"),
            "reply_topic": channel_name(_str(raw, "reply_topic")),
        }
    else:
        if not _str(raw, "exchange") and not _str(raw, "routing_key"):
            issues.append(f"{where}.routing_key: podaj kolejkę (klucz routingu) albo exchange")
        op |= {
            "exchange": _str(raw, "exchange"),
            "routing_key": _str(raw, "routing_key"),
            "reply_queue": channel_name(_str(raw, "reply_queue")),
        }
    if not op["name"]:
        op["name"] = label(kind, op)
    op |= {
        "request": raw.get("request"),
        "response": raw.get("response"),
        # nazwy pól maskowanych w krokach przebiegu (np. pesel)
        "masked": _names(raw, "masked"),
        "errors": _errors(raw.get("errors"), side, issues, where),
    }
    return op


def label(kind: str, op: dict[str, Any]) -> str:
    """Krótki opis operacji: `POST /customers`, `CreateCustomer`, temat albo kolejka."""
    if kind == "rest":
        return f"{op.get('method', 'POST')} {op.get('path', '/')}"
    if kind == "soap":
        return str(op.get("operation") or "")
    return str(
        op.get("topic") or op.get("queue") or op.get("routing_key") or op.get("exchange") or ""
    )


def _service_config(
    kind: str, side: str, raw: dict[str, Any], issues: list[str], where: str, base: str = ""
) -> dict[str, Any]:
    if side == "exposed":
        if kind == "rest":
            auth = raw.get("auth") or {}
            if isinstance(auth, dict) and auth.get("header"):
                if not _HEADER.match(str(auth["header"])):
                    issues.append(f"{where}.auth.header: niepoprawna nazwa nagłówka")
                return {
                    "auth": {
                        "header": str(auth["header"]),
                        "expected": str(auth.get("expected", "")),
                    }
                }
            return {}
        if kind == "soap":
            version = _str(raw, "soap_version", "1.1")
            if version not in SOAP_VERSIONS:
                issues.append(f"{where}.soap_version: 1.1 albo 1.2")
            return {
                "namespace": _str(raw, "namespace") or "urn:freerest:connector",
                "soap_version": version,
            }
        return {"correlation": _correlation(raw, issues, where)}
    if kind == "rest":
        return {
            "base_url": _service_url(raw, "base_url", base, issues, where),
            "headers": _dict(raw, "headers", issues, where),
        }
    if kind == "soap":
        version = _str(raw, "soap_version", "1.1")
        if version not in SOAP_VERSIONS:
            issues.append(f"{where}.soap_version: 1.1 albo 1.2")
        return {
            "url": _service_url(raw, "url", base, issues, where),
            "namespace": _str(raw, "namespace") or "urn:freerest:target",
            "soap_version": version,
        }
    if kind == "kafka":
        internal = bool(raw.get("internal", not raw.get("bootstrap")))
        if not internal and not _str(raw, "bootstrap"):
            issues.append(f"{where}.bootstrap: podaj adres serwera albo wybierz wbudowany")
        return {
            "internal": internal,
            "bootstrap": "" if internal else _str(raw, "bootstrap"),
            "headers": _dict(raw, "headers", issues, where),
        }
    internal = bool(raw.get("internal", not raw.get("url")))
    if not internal and not _str(raw, "url").startswith(("amqp://", "amqps://")):
        issues.append(f"{where}.url: adres amqp:// albo wybierz wbudowany serwer")
    return {"internal": internal, "url": "" if internal else _str(raw, "url")}


def normalize_systems(raw: Any, issues: list[str]) -> list[dict[str, Any]]:
    """Systemy docelowe: nazwa, wspólny adres (opcjonalny) i poświadczenie."""
    out: list[dict[str, Any]] = []
    for i, system in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(system, dict):
            continue
        base = _str(system, "base_url")
        if base:
            parts = urlsplit(base)
            if parts.scheme not in ("http", "https") or not parts.hostname:
                issues.append(f"target.systems[{i}].base_url: adres http:// albo https://")
        out.append(
            {
                "id": _str(system, "id") or new_id(),
                "name": _str(system, "name") or f"System {i + 1}",
                "base_url": base.rstrip("/"),
                "credential_id": _str(system, "credential_id"),
            }
        )
    return out


def normalize_target(raw: Any, issues: list[str]) -> dict[str, Any]:
    target = upgrade_target(raw if isinstance(raw, dict) else {})
    systems = normalize_systems(target["systems"], issues)
    # id nadane przy normalizacji: usługi odwołują się po starym albo nowym id w tej samej kolejności
    ids = {old.get("id"): new["id"] for old, new in zip(target["systems"], systems, strict=True)}
    for svc in target["services"]:
        svc["system"] = ids.get(svc.get("system"), svc.get("system"))
    bases = {s["id"]: s["base_url"] for s in systems}
    return {
        "systems": systems,
        "services": normalize_services(target["services"], "target", issues, bases),
    }


def normalize_services(
    raw: Any, side: str, issues: list[str], bases: dict[str, str] | None = None
) -> list[dict[str, Any]]:
    """Usługi strony (`exposed` albo `target`) z operacjami. Slug usługi unikalny po stronie B,
    po stronie C w obrębie systemu docelowego."""
    out: list[dict[str, Any]] = []
    slugs: set[tuple[str, str]] = set()
    for i, svc in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(svc, dict):
            continue
        where = f"{side}.services[{i}]"
        kind = _str(svc, "kind", "rest")
        if kind not in KINDS:
            issues.append(f"{where}.kind: dozwolone {', '.join(KINDS)}")
            kind = "rest"
        name = _str(svc, "name") or _str(svc, "slug") or f"usługa {i + 1}"
        slug = slugify(_str(svc, "slug") or name)
        if not slug:
            issues.append(f"{where}.slug: nazwa usługi musi dawać się zamienić na klucz")
        elif (_str(svc, "system"), slug) in slugs:
            issues.append(f"{where}.slug: usługa „{slug}” już jest")
        slugs.add((_str(svc, "system"), slug))
        ops = [
            _operation(kind, side, op, issues, f"{where}.operations[{j}]")
            for j, op in enumerate(svc.get("operations") or [])
            if isinstance(op, dict)
        ]
        _check_duplicates(kind, ops, issues, where)
        out.append(
            {
                "id": _str(svc, "id") or new_id(),
                "slug": slug,
                "name": name,
                "kind": kind,
                **({"system": _str(svc, "system")} if side == "target" else {}),
                **_service_config(
                    kind, side, svc, issues, where, (bases or {}).get(_str(svc, "system"), "")
                ),
                "operations": ops,
            }
        )
    return out


def _check_duplicates(kind: str, ops: list[dict[str, Any]], issues: list[str], where: str) -> None:
    seen: set[tuple[str, ...]] = set()
    for j, op in enumerate(ops):
        if kind == "rest":
            key: tuple[str, ...] = (op["method"], path_signature(op["path"]))
        elif kind == "soap":
            key = (op["operation"],)
        else:
            continue
        if key in seen:
            issues.append(
                f"{where}.operations[{j}]: operacja {' '.join(key)} już jest w tej usłudze"
            )
        seen.add(key)


def operations(services: list[dict[str, Any]]) -> dict[str, tuple[dict[str, Any], dict[str, Any]]]:
    """id operacji → (usługa, operacja)."""
    return {op["id"]: (svc, op) for svc in services for op in svc.get("operations") or []}


def _xslt(raw: Any, issues: list[str], where: str) -> dict[str, str] | None:
    """Arkusz połączenia `{name, content}`. Zastępuje reguły mappingu tej strony."""
    if not isinstance(raw, dict) or not str(raw.get("content") or "").strip():
        return None
    content = str(raw["content"])
    try:
        compile_xslt(content)
    except XsltError as exc:
        issues.append(f"{where}: {exc}")
    return {"name": _str(raw, "name") or "mapping.xsl", "content": content}


def normalize_routes(
    raw: Any, exposed: list[dict[str, Any]], target: list[dict[str, Any]], issues: list[str]
) -> list[dict[str, Any]]:
    """Połączenia: jedno na operację B. Połączenie do nieistniejącej operacji jest pomijane (usunięta operacja)."""
    ex_ops, tg_ops = operations(exposed), operations(target)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, route in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(route, dict):
            continue
        ex_id, tg_id = _str(route, "exposed_op"), _str(route, "target_op")
        if ex_id not in ex_ops or tg_id not in tg_ops or ex_id in seen:
            continue
        seen.add(ex_id)
        ex_errors = {e["id"] for e in ex_ops[ex_id][1]["errors"]}
        tg_errors = {e["id"] for e in tg_ops[tg_id][1]["errors"]}
        errors: list[dict[str, Any]] = []
        for err in route.get("errors") or []:
            if not isinstance(err, dict):
                continue
            source = _str(err, "source")
            if source not in tg_errors and source not in TECHNICAL:
                continue
            target_err = _str(err, "target")
            if target_err and target_err not in ex_errors:
                continue
            entry: dict[str, Any] = {
                "source": source,
                "target": target_err,
                "mapping": err.get("mapping") if isinstance(err.get("mapping"), list) else [],
            }
            retry = err.get("retry")
            if isinstance(retry, dict) and int(retry.get("count") or 0) > 0:
                entry["retry"] = {
                    "count": min(int(retry["count"]), 10),
                    "backoff_ms": max(0, min(int(retry.get("backoff_ms") or 0), 30_000)),
                }
            errors.append(entry)
        for key in ("request_mapping", "response_mapping"):
            if not isinstance(route.get(key) or [], list):
                issues.append(f"routes[{i}].{key}: lista reguł")
        entry_out: dict[str, Any] = {
            "exposed_op": ex_id,
            "target_op": tg_id,
            "request_mapping": route.get("request_mapping") or [],
            "response_mapping": route.get("response_mapping") or [],
            "errors": errors,
        }
        for key in ("request_xslt", "response_xslt"):
            sheet = _xslt(route.get(key), issues, f"routes[{i}].{key}")
            if sheet:
                entry_out[key] = sheet
        out.append(entry_out)
    return out


def target_config(
    svc: dict[str, Any], op: dict[str, Any], system: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Konfiguracja dla transportu (D32) z usługi i operacji C. Parametry ścieżki i query z `{{target.*}}`."""
    kind = svc["kind"]
    base = str((system or {}).get("base_url") or "")
    if kind == "rest":
        path = _PARAM.sub(lambda m: "{{target.path." + m.group(1) + "}}", op.get("path") or "/")
        return {
            "kind": kind,
            "base_url": join_url(base, svc.get("base_url", "")),
            "method": op.get("method", "POST"),
            "path": "" if path == "/" else path,
            "headers": dict(svc.get("headers") or {}),
            "query": {q: "{{target.query." + q + "}}" for q in op.get("query") or []},
        }
    if kind == "soap":
        return {
            "kind": kind,
            "url": join_url(base, svc.get("url", "")),
            "operation": op.get("operation", ""),
            "action": op.get("action", ""),
            "namespace": svc.get("namespace", ""),
            "soap_version": svc.get("soap_version", "1.1"),
        }
    if kind == "kafka":
        return {
            "kind": kind,
            "internal": svc.get("internal", True),
            "bootstrap": svc.get("bootstrap", ""),
            "topic": op.get("topic", ""),
            "key": op.get("key", ""),
            "headers": dict(svc.get("headers") or {}),
            "reply": {"topic": op["reply_topic"]} if op.get("reply_topic") else None,
        }
    return {
        "kind": kind,
        "internal": svc.get("internal", True),
        "url": svc.get("url", ""),
        "exchange": op.get("exchange", ""),
        "routing_key": op.get("routing_key", ""),
        "properties": {},
        "reply": {"queue": op["reply_queue"]} if op.get("reply_queue") else None,
    }
