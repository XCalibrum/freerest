"""Cel REST: adres z `base_url` + szablon ścieżki, query i nagłówki z szablonów, ciało JSON."""

import json
import re
from typing import Any
from urllib.parse import quote

from modules.connectors.transports import TargetResult
from modules.connectors.transports.http import finish, send
from modules.credentials import ResolvedCredential
from modules.mapping import render

NO_BODY = ("GET", "DELETE", "HEAD")
_PLACEHOLDER = re.compile(r"\{\{\s*([^}]+?)\s*\}\}")


def _text(value: Any) -> str:
    if value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def build_url(target: dict[str, Any], ctx: dict[str, Any]) -> str:
    """`base_url` + ścieżka z szablonem. Wartości wstawione w ścieżkę są kodowane jak segment adresu."""
    path = _PLACEHOLDER.sub(
        lambda m: quote(_text(render("{{" + m.group(1) + "}}", ctx)), safe="-._~:@"),
        str(target.get("path") or ""),
    )
    base = str(target.get("base_url") or "").rstrip("/")
    return f"{base}/{path.lstrip('/')}" if path.strip("/") else base


class RestTransport:
    async def call(
        self,
        target: dict[str, Any],
        payload: Any,
        cred: ResolvedCredential | None,
        timeout: float,
        ctx: dict[str, Any] | None = None,
    ) -> TargetResult:
        ctx = {**(ctx or {}), "payload": payload}
        method = str(target.get("method") or "POST").upper()
        url = build_url(target, ctx)
        headers = {str(k): _text(render(v, ctx)) for k, v in (target.get("headers") or {}).items()}
        params = {str(k): _text(render(v, ctx)) for k, v in (target.get("query") or {}).items()}
        params = {k: v for k, v in params.items() if v != ""}
        content = None
        shown = None
        if method not in NO_BODY and payload is not None:
            headers.setdefault("Content-Type", "application/json")
            content = json.dumps(payload, ensure_ascii=False).encode()
            shown = payload
        headers.setdefault("Accept", "application/json")
        error, resp = await send(
            method,
            url,
            cred=cred,
            timeout=timeout,
            headers=headers,
            params=params,
            content=content,
            shown_body=shown,
        )
        if error is not None or resp is None:
            return error  # type: ignore[return-value]
        result = finish(resp, TargetResult(outcome="ok"))
        ctype = resp.headers.get("content-type", "")
        if resp.content and "json" in ctype:
            try:
                result.body = resp.json()
            except ValueError:
                result.outcome = "invalid_response"
                result.message = "System docelowy zwrócił niepoprawny JSON."
                result.body = resp.text
                return result
        else:
            result.body = resp.text or None
        if not 200 <= resp.status_code < 300:
            result.outcome = "http_error"
            result.message = f"System docelowy odpowiedział statusem {resp.status_code}."
        return result
