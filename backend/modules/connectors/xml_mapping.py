"""XSLT w połączeniu: jaki XML dostaje arkusz i co z jego wyniku trafia dalej.

Wejście arkusza: dla strony SOAP element z `Body` koperty (z przestrzenią nazw), dla pozostałych
`<request><body/><path/><query/></request>` albo `<response><body/></response>`.
Wynik: dla strony SOAP element trafia wprost do `Body`, dla pozostałych zamieniany jest na JSON."""

from typing import Any

from modules.mapping import from_xml, to_xml, transform

#: klucze mappingu połączenia z arkuszem
KEYS = {"zadanie": "request_xslt", "odpowiedz": "response_xslt"}


class XmlBody(str):
    """Gotowy XML do włożenia w `Body` koperty SOAP (bez budowania z JSON)."""


def request_source(svc: dict[str, Any], op: dict[str, Any], inbound: dict[str, Any]) -> str:
    if svc.get("kind") == "soap":
        return str(inbound.get("xml") or "") or to_xml(
            str(op.get("operation") or "Operation"),
            inbound.get("body") or {},
            str(svc.get("namespace") or ""),
        )
    data = {k: inbound.get(k) for k in ("body", "path", "query")}
    return to_xml("request", {k: v for k, v in data.items() if v not in (None, {})})


def response_source(svc: dict[str, Any], op: dict[str, Any], body: Any, raw: str = "") -> str:
    if svc.get("kind") == "soap":
        if raw:
            return soap_body_element(raw)
        name = f"{op.get('operation') or 'Operation'}Response"
        return to_xml(name, body or {}, str(svc.get("namespace") or ""))
    return to_xml("response", {} if body is None else {"body": body})


def soap_body_element(envelope: str) -> str:
    """Pierwszy element `Body` koperty jako samodzielny dokument."""
    from lxml import etree

    from modules.mapping import parse_xml

    text = envelope.split("?>", 1)[1] if envelope.lstrip().startswith("<?xml") else envelope
    root = parse_xml(text)
    body = next((c for c in root if isinstance(c.tag, str) and c.tag.endswith("}Body")), None)
    first = None if body is None else next((c for c in body if isinstance(c.tag, str)), None)
    return "" if first is None else etree.tostring(first, encoding="unicode", with_tail=False)


def apply_request(sheet: str, source: str, target_kind: str) -> dict[str, Any]:
    """`{body, path, query}` dla C z wyniku arkusza."""
    result = transform(sheet, source)
    if target_kind == "soap":
        return {"body": XmlBody(result), "path": {}, "query": {}}
    data = from_xml(result)
    if isinstance(data, dict) and data and set(data) <= {"body", "path", "query"}:
        return {
            "body": data.get("body"),
            "path": data.get("path") or {},
            "query": data.get("query") or {},
        }
    return {"body": data, "path": {}, "query": {}}


def apply_response(sheet: str, source: str, exposed_kind: str) -> Any:
    """Odpowiedź dla A z wyniku arkusza."""
    result = transform(sheet, source)
    return XmlBody(result) if exposed_kind == "soap" else from_xml(result)


def preview(
    side: str, svc: dict[str, Any], op: dict[str, Any], other: dict[str, Any], sheet: str
) -> dict[str, Any]:
    """Wejście arkusza z przykładu operacji i (gdy jest arkusz) wynik. `other`: usługa po drugiej stronie."""
    if side == "zadanie":
        inbound = {"body": op.get("request"), "path": {}, "query": {}}
        source = request_source(svc, op, inbound)
    else:
        source = response_source(svc, op, op.get("response"))
    out: dict[str, Any] = {"input": source, "output": "", "payload": None}
    if sheet.strip():
        out["output"] = transform(sheet, source)
        if other.get("kind") != "soap":
            out["payload"] = from_xml(out["output"])
    return out
