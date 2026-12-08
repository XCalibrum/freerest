"""soap: parsowanie kopert SOAP i budowanie odpowiedzi SOAP."""

from contextvars import ContextVar
from xml.etree import ElementTree as RawET

from defusedxml import ElementTree as ET


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _element_to_dict(el: RawET.Element) -> dict | str:
    children = list(el)
    if not children:
        return (el.text or "").strip()
    out: dict = {}
    for child in children:
        key = _local(child.tag)
        value = _element_to_dict(child)
        if key in out:
            if not isinstance(out[key], list):
                out[key] = [out[key]]
            out[key].append(value)  # type: ignore[union-attr]
        else:
            out[key] = value
    return out


def parse_envelope(xml_text: str) -> tuple[str, dict]:
    """Zwraca (nazwa operacji, mapa pól ciało). Bez namespace'ów w kluczach."""
    root = ET.fromstring(xml_text)
    body = next((c for c in root if _local(c.tag) == "Body"), None)
    if body is None:
        raise ValueError("Brak Body w kopercie SOAP")
    op = next(iter(body), None)
    if op is None:
        raise ValueError("Pusty Body")
    content = _element_to_dict(op)
    return _local(op.tag), content if isinstance(content, dict) else {}


SOAP11_NS = "http://schemas.xmlsoap.org/soap/envelope/"
SOAP12_NS = "http://www.w3.org/2003/05/soap-envelope"
# wersja koperty bieżącego żądania: odpowiedź i Fault idą w tej samej wersji
_version: ContextVar[str] = ContextVar("soap_version", default="1.1")


def use_version_of(xml_text: str) -> str:
    """Ustawia wersję SOAP odpowiedzi wg przestrzeni nazw koperty żądania (1.1 albo 1.2)."""
    version = "1.2" if SOAP12_NS in xml_text[:2000] else "1.1"
    _version.set(version)
    return version


def _envelope(body: str, extra_ns: str = "") -> str:
    ns = SOAP12_NS if _version.get() == "1.2" else SOAP11_NS
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<soap:Envelope xmlns:soap="{ns}"{extra_ns}><soap:Body>{body}</soap:Body></soap:Envelope>'
    )


def render_success(operation: str, data: object) -> str:
    """Odpowiedź `{operacja}Response`: pola słownika wprost w elemencie (document/literal wrapped),
    lista albo wartość prosta — w elementach `return`."""
    if isinstance(data, dict):
        inner = "".join(_dict_to_xml(k, v) for k, v in data.items())
    else:
        inner = _dict_to_xml("return", data)
    return _envelope(
        f"<ns:{operation}Response>{inner}</ns:{operation}Response>", ' xmlns:ns="urn:freerest"'
    )


def render_fault(code: str, message: str, server: bool = False) -> str:
    """Koperta z Fault; błędy 5xx to `Server` (1.1) / `Receiver` (1.2), inne `Client` / `Sender`."""
    text = f"{_escape(message)} ({code})"
    if _version.get() == "1.2":
        who = "soap:Receiver" if server else "soap:Sender"
        return _envelope(
            f"<soap:Fault><soap:Code><soap:Value>{who}</soap:Value></soap:Code>"
            f'<soap:Reason><soap:Text xml:lang="pl">{text}</soap:Text></soap:Reason></soap:Fault>'
        )
    who = "soap:Server" if server else "soap:Client"
    return _envelope(
        f"<soap:Fault><faultcode>{who}</faultcode><faultstring>{text}</faultstring></soap:Fault>"
    )


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _dict_to_xml(tag: str, value: object) -> str:
    if isinstance(value, dict):
        inner = "".join(_dict_to_xml(k, v) for k, v in value.items())
        return f"<ns:{tag}>{inner}</ns:{tag}>"
    if isinstance(value, list):
        return "".join(_dict_to_xml(tag, item) for item in value)
    if value is None:
        return f"<ns:{tag}/>"
    if isinstance(value, bool):  # xsd:boolean pisze się małymi literami
        return f"<ns:{tag}>{str(value).lower()}</ns:{tag}>"
    return f"<ns:{tag}>{_escape(str(value))}</ns:{tag}>"


def render_request(
    operation: str, data: object, namespace: str = "urn:freerest", soap_version: str = "1.1"
) -> str:
    """Koperta żądania SOAP 1.1 albo 1.2 (document/literal wrapped): `<ns:{operacja}>` z polami słownika.
    Używa jej wysyłka zwrotna (`publish.webhook`) i łączniki (R20), gdy freerest sam woła inny system."""
    if isinstance(data, dict):
        inner = "".join(_dict_to_xml(k, v) for k, v in data.items())
    else:
        inner = _dict_to_xml("value", data)
    ns = _escape(namespace).replace('"', "&quot;")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<soap:Envelope xmlns:soap="{SOAP12_NS if soap_version == "1.2" else SOAP11_NS}" xmlns:ns="{ns}"><soap:Body>'
        f"<ns:{operation}>{inner}</ns:{operation}></soap:Body></soap:Envelope>"
    )


def wrap_envelope(body_xml: str, soap_version: str = "1.1") -> str:
    """Koperta wokół gotowego XML (np. wyniku XSLT), wstawianego w `Body` bez zmian."""
    ns = SOAP12_NS if soap_version == "1.2" else SOAP11_NS
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<soap:Envelope xmlns:soap="{ns}"><soap:Body>{body_xml}</soap:Body></soap:Envelope>'
    )


def _text_of(node: RawET.Element | None, *path: str) -> str:
    for name in path:
        if node is None:
            return ""
        node = next((c for c in node if _local(c.tag) == name), None)
    return "" if node is None else "".join(node.itertext()).strip()


def parse_response(xml_text: str) -> dict:
    """Odpowiedź SOAP od innego systemu: ``{"version", "operation", "body", "fault"}``.

    ``fault`` (gdy jest): ``code``, ``string``, ``detail`` (słownik) w SOAP 1.1 i 1.2. ``body`` to pola
    pierwszego elementu w Body (np. ``{operacja}Response``). Zła koperta = ``ValueError``."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"To nie jest poprawny XML: {exc}") from exc
    if _local(root.tag) != "Envelope":
        raise ValueError("Odpowiedź nie jest kopertą SOAP")
    version = "1.2" if root.tag.startswith("{" + SOAP12_NS) else "1.1"
    body = next((c for c in root if _local(c.tag) == "Body"), None)
    if body is None:
        raise ValueError("Brak Body w kopercie SOAP")
    first = next(iter(body), None)
    if first is None:
        return {"version": version, "operation": "", "body": {}, "fault": None}
    if _local(first.tag) == "Fault":
        if version == "1.2":
            code = _text_of(first, "Code", "Value")
            text = _text_of(first, "Reason", "Text")
            detail_node = next((c for c in first if _local(c.tag) == "Detail"), None)
        else:
            code = _text_of(first, "faultcode")
            text = _text_of(first, "faultstring")
            detail_node = next((c for c in first if _local(c.tag) == "detail"), None)
        detail = _element_to_dict(detail_node) if detail_node is not None else {}
        fault = {"code": code.rsplit(":", 1)[-1], "string": text, "detail": detail or {}}
        return {"version": version, "operation": "Fault", "body": {}, "fault": fault}
    content = _element_to_dict(first)
    return {
        "version": version,
        "operation": _local(first.tag),
        "body": content if isinstance(content, dict) else {"value": content},
        "fault": None,
    }
