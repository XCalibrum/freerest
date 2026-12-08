"""Wspólna wysyłka HTTP do C (REST i SOAP): klient z ochroną SSRF, poświadczenie, klasyfikacja błędów sieci."""

import asyncio
import time
from typing import Any

import httpx

from app.core import outbound
from app.core.outbound import OutboundDenied
from modules.connectors.transports import TargetResult, hide_headers, hide_params
from modules.credentials import CredentialApplyError, ResolvedCredential, apply_credential


async def send(
    method: str,
    url: str,
    *,
    cred: ResolvedCredential | None,
    timeout: float,
    headers: dict[str, str],
    params: dict[str, Any] | None = None,
    content: bytes | None = None,
    shown_body: Any = None,
) -> tuple[TargetResult | None, httpx.Response | None]:
    """Wysyła żądanie. Zwraca (wynik błędu sieci, None) albo (None, odpowiedź)."""
    started = time.monotonic()
    kwargs: dict[str, Any] = {"headers": dict(headers), "params": dict(params or {})}
    request_info: dict[str, Any] = {"method": method, "url": url, "body": shown_body}

    def failed(outcome: str, message: str, status: int = 0, body: Any = None) -> TargetResult:
        request_info["headers"] = hide_headers(kwargs.get("headers") or {}, cred)
        request_info["query"] = hide_params(kwargs.get("params") or {}, cred)
        return TargetResult(
            outcome=outcome,
            status=status,
            body=body,
            message=message,
            duration_ms=int((time.monotonic() - started) * 1000),
            request=request_info,
        )

    try:
        async with outbound.client(timeout=timeout) as client:
            await apply_credential(kwargs, cred, client)
            request_info["headers"] = hide_headers(kwargs["headers"], cred)
            request_info["query"] = hide_params(kwargs["params"], cred)
            # twardy limit całego wywołania (także dla transportów bez własnych limitów, np. ASGI)
            resp = await asyncio.wait_for(
                client.request(method, url, content=content, **kwargs), timeout
            )
            await resp.aread()
    except CredentialApplyError as exc:
        return failed(
            "http_error", exc.message, 401, {"error": {"code": exc.code, "message": exc.message}}
        ), None
    except (httpx.TimeoutException, TimeoutError):
        return failed(
            "timeout", f"System docelowy nie odpowiedział w {int(timeout * 1000)} ms."
        ), None
    except OutboundDenied as exc:
        return failed("connection", f"Połączenie zablokowane: {exc.message}"), None
    except httpx.HTTPError as exc:
        return failed(
            "connection", f"Brak połączenia z systemem docelowym ({type(exc).__name__})."
        ), None
    resp.extensions["freerest_request"] = request_info
    resp.extensions["freerest_started"] = started
    return None, resp


def finish(resp: httpx.Response, result: TargetResult) -> TargetResult:
    result.status = resp.status_code
    result.headers = {k: v for k, v in resp.headers.items() if k.lower() not in ("set-cookie",)}
    result.raw = resp.text
    result.request = resp.extensions.get("freerest_request", {})
    result.duration_ms = int(
        (time.monotonic() - resp.extensions.get("freerest_started", time.monotonic())) * 1000
    )
    return result
