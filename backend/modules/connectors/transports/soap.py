"""Cel SOAP: koperta 1.1/1.2 z payloadu, nagłówek `SOAPAction` (1.1) albo `action` (1.2), rozpoznanie Fault."""

from typing import Any

from modules.connectors.transports import TargetResult
from modules.connectors.transports.http import finish, send
from modules.connectors.xml_mapping import XmlBody
from modules.credentials import ResolvedCredential
from modules.soap import parse_response, render_request, wrap_envelope


class SoapTransport:
    async def call(
        self,
        target: dict[str, Any],
        payload: Any,
        cred: ResolvedCredential | None,
        timeout: float,
        ctx: dict[str, Any] | None = None,
    ) -> TargetResult:
        version = str(target.get("soap_version") or "1.1")
        operation = str(target.get("operation") or "Operation")
        action = str(target.get("action") or operation)
        if isinstance(payload, XmlBody):
            envelope = wrap_envelope(payload, version)
        else:
            envelope = render_request(
                operation,
                payload if payload is not None else {},
                str(target.get("namespace") or "urn:freerest"),
                version,
            )
        if version == "1.2":
            headers = {"Content-Type": f'application/soap+xml; charset=utf-8; action="{action}"'}
        else:
            headers = {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": f'"{action}"'}
        error, resp = await send(
            "POST",
            str(target.get("url") or ""),
            cred=cred,
            timeout=timeout,
            headers=headers,
            content=envelope.encode(),
            shown_body=envelope,
        )
        if error is not None or resp is None:
            return error  # type: ignore[return-value]
        result = finish(resp, TargetResult(outcome="ok"))
        try:
            parsed = parse_response(resp.text)
        except ValueError as exc:
            result.outcome = (
                "http_error" if not 200 <= resp.status_code < 300 else "invalid_response"
            )
            result.message = f"Odpowiedź SOAP nie do odczytania: {exc}"
            result.body = resp.text
            return result
        if parsed["fault"]:
            result.outcome = "soap_fault"
            result.fault = parsed["fault"]
            result.body = {"fault": parsed["fault"]}
            result.message = f"SOAP Fault {parsed['fault']['code']}: {parsed['fault']['string']}"
            return result
        result.body = parsed["body"]
        if not 200 <= resp.status_code < 300:
            result.outcome = "http_error"
            result.message = f"System docelowy odpowiedział statusem {resp.status_code}."
        return result
