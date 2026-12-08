"""Wejście operacji B wspólne dla HTTP i MCP: kontrola nagłówka i budowa `inbound` dla potoku."""

from typing import Any

from modules.connectors.models import ConnectorDef
from modules.connectors.xml_mapping import soap_body_element


def authorized(svc: dict[str, Any], headers: dict[str, str]) -> bool:
    """Literalne porównanie nagłówka usługi B (D8). `headers` mają klucze małymi literami."""
    auth = svc.get("auth") or {}
    if not auth.get("header"):
        return True
    return headers.get(str(auth["header"]).lower()) == str(auth.get("expected", ""))


def soap_inbound(
    conn: ConnectorDef,
    op: dict[str, Any],
    envelope: str,
    headers: dict[str, str],
    fields: dict[str, Any],
) -> dict[str, Any]:
    """Arkusz XSLT na żądaniu potrzebuje elementu z `Body` (`XsltError`, gdy go nie da się wyjąć)."""
    inbound = {
        "method": "POST",
        "path": {},
        "query": {},
        "header": headers,
        "body": fields,
        "operation": str(op.get("operation") or ""),
    }
    if any(r.get("exposed_op") == op["id"] and r.get("request_xslt") for r in conn.routes or []):
        inbound["xml"] = soap_body_element(envelope)
    return inbound
