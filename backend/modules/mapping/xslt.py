"""Transformacje XSLT 1.0 i zamiana JSON ↔ XML.

Arkusz pochodzi od użytkownika, XML bywa od obcego systemu: bez DTD i encji, bez sieci i plików
(`xsl:import`, `xsl:include` odrzucane, `document()` zablokowane przez kontrolę dostępu)."""

import re
from typing import Any

from lxml import etree

from app.core.redaction import mask

MAX_SIZE = 200_000
_XSL = "http://www.w3.org/1999/XSL/Transform"
_NAME = re.compile(r"[^A-Za-z0-9_.-]")


class XsltError(ValueError):
    """Arkusz albo XML nie do przetworzenia (komunikat dla człowieka)."""


def parse_xml(text: str) -> etree._Element:
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    if "<!DOCTYPE" in text:
        raise XsltError("DTD (<!DOCTYPE>) jest niedozwolone")
    try:
        return etree.fromstring(text.encode(), parser)
    except etree.XMLSyntaxError as exc:
        raise XsltError(f"niepoprawny XML: {exc}") from exc


def compile_xslt(content: str) -> etree.XSLT:
    if len(content) > MAX_SIZE:
        raise XsltError(f"arkusz większy niż {MAX_SIZE // 1000} kB")
    root = parse_xml(content)
    if next(root.iter(f"{{{_XSL}}}import", f"{{{_XSL}}}include"), None) is not None:
        raise XsltError("xsl:import i xsl:include są niedozwolone")
    try:
        return etree.XSLT(root, access_control=etree.XSLTAccessControl.DENY_ALL)
    except etree.XSLTParseError as exc:
        raise XsltError(f"niepoprawny arkusz XSLT: {exc}") from exc


def transform(content: str, source: str) -> str:
    """Arkusz na dokumencie. Wynik musi mieć element główny (XML), zwracany bez deklaracji."""
    sheet = compile_xslt(content)
    document = parse_xml(source)
    try:
        result = sheet(document)
    except etree.XSLTApplyError as exc:
        raise XsltError(f"transformacja nie powiodła się: {exc}") from exc
    root = result.getroot()
    if root is None:
        raise XsltError("transformacja nie dała elementu XML")
    return etree.tostring(root, encoding="unicode")


def _tag(name: str) -> str:
    tag = _NAME.sub("_", name) or "_"
    return tag if tag[0].isalpha() or tag[0] == "_" else f"_{tag}"


def _fill(el: etree._Element, value: Any, ns: str) -> None:
    prefix = f"{{{ns}}}" if ns else ""
    if isinstance(value, dict):
        for key, child in value.items():
            for item in child if isinstance(child, list) else [child]:
                _fill(etree.SubElement(el, prefix + _tag(str(key))), item, ns)
    elif isinstance(value, list):
        for item in value:
            _fill(etree.SubElement(el, prefix + "item"), item, ns)
    elif isinstance(value, bool):
        el.text = str(value).lower()
    elif value is not None:
        el.text = str(value)


def to_xml(root: str, data: Any, namespace: str = "") -> str:
    """JSON → XML: klucze to elementy, lista to powtórzony element, wartość pusta to pusty element."""
    tag = f"{{{namespace}}}{_tag(root)}" if namespace else _tag(root)
    el = etree.Element(tag, nsmap={"ns": namespace} if namespace else None)
    try:
        _fill(el, data, namespace)
    except ValueError as exc:  # znaki niedozwolone w XML
        raise XsltError(f"danych nie da się zapisać jako XML: {exc}") from exc
    return etree.tostring(el, encoding="unicode")


def _value(el: etree._Element) -> Any:
    kind = el.get("json", "")
    children = [c for c in el if isinstance(c.tag, str)]
    if kind == "array":
        return [_value(c) for c in children]
    if children:
        return _object(children)
    text = (el.text or "").strip()
    if kind == "null":
        return None
    if kind == "boolean":
        return text in ("true", "1")
    if kind == "number":
        try:
            return int(text) if re.fullmatch(r"-?\d+", text) else float(text)
        except ValueError as exc:
            raise XsltError(f"„{text}” nie jest liczbą ({etree.QName(el).localname})") from exc
    return text


def _object(children: list[etree._Element]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    repeated: set[str] = set()
    for child in children:
        key = etree.QName(child).localname
        value = _value(child)
        if key not in out:
            out[key] = value
        elif key in repeated:
            out[key].append(value)
        else:
            out[key] = [out[key], value]
            repeated.add(key)
    return out


def from_xml(text: str) -> Any:
    """XML → JSON (bez elementu głównego i przestrzeni nazw). Typy podpowiada atrybut
    `json="number|boolean|array|null"`, bez niego wartości są tekstem."""
    return _value(parse_xml(text))


def mask_xml(text: str, keys: set[str]) -> str:
    """Maskuje treść elementów o nazwach z `keys`. Tekst, który nie jest XML, wraca bez zmian."""
    if not keys or not text.lstrip().startswith("<"):
        return text
    try:
        root = parse_xml(re.sub(r"^\s*<\?xml[^>]*\?>", "", text))
    except XsltError:
        return text
    hit = False
    for el in root.iter(etree.Element):
        if etree.QName(el).localname in keys and el.text and el.text.strip():
            el.text = mask(el.text)
            hit = True
    return etree.tostring(root, encoding="unicode") if hit else text
