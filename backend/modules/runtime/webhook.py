"""Wysyłka zwrotna (`publish.webhook`): mock po udanym żądaniu sam woła inny system.

Ten sam ładunek co publikacja na temat i kolejkę (`publish.payload`) idzie żądaniem POST jako JSON albo jako
koperta SOAP 1.1 (`format: soap`, element `operation` w przestrzeni `namespace`). Błąd odbiorcy nie zmienia
odpowiedzi mocka: wynik wysyłki trafia do logu „Kto się łączy” jako wpis `webhook` ze statusem (0 = brak
połączenia).
"""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from modules.runtime.activity import record_access
from modules.soap import render_request

log = logging.getLogger("freerest.webhook")
TIMEOUT_S = 5.0
FORMATS = ("json", "soap")

#: transport HTTP podmieniany w testach (httpx.MockTransport)
transport: httpx.AsyncBaseTransport | None = None


def build_request(cfg: dict[str, Any], payload: Any) -> tuple[str, bytes, dict[str, str]]:
    """Adres, treść i nagłówki wysyłki. Zły adres albo format = ``ValueError`` z czytelnym powodem."""
    url = str(cfg.get("url") or "").strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError("Adres wysyłki zwrotnej musi zaczynać się od http:// albo https://.")
    fmt = str(cfg.get("format") or "json")
    if fmt not in FORMATS:
        raise ValueError("Format wysyłki zwrotnej to json albo soap.")
    headers = {str(k): str(v) for k, v in (cfg.get("headers") or {}).items()}
    if fmt == "soap":
        operation = str(cfg.get("operation") or "Notify")
        body = render_request(operation, payload, str(cfg.get("namespace") or "urn:freerest"))
        headers.setdefault("Content-Type", "text/xml; charset=utf-8")
        headers.setdefault("SOAPAction", f'"{operation}"')
        return url, body.encode(), headers
    headers.setdefault("Content-Type", "application/json")
    return url, json.dumps(payload, ensure_ascii=False).encode(), headers


async def deliver(session: Any, system_slug: str, cfg: dict[str, Any], payload: Any) -> int:
    """Wysyła ładunek i zapisuje wynik w logu systemu. Zwraca status odpowiedzi (0 = brak połączenia)."""
    try:
        url, body, headers = build_request(cfg, payload)
    except ValueError as exc:
        log.warning("Wysyłka zwrotna %s pominięta: %s", system_slug, exc)
        await record_access(
            session, system=system_slug, kind="webhook", client="", target=str(exc), status=0
        )
        return 0
    status = 0
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S, transport=transport) as client:
            status = (await client.post(url, content=body, headers=headers)).status_code
    except httpx.HTTPError as exc:
        log.warning("Wysyłka zwrotna do %s nieudana: %s", url, exc)
    await record_access(
        session,
        system=system_slug,
        kind="webhook",
        client=httpx.URL(url).host,
        target=f"POST {_redacted(url)}",
        status=status,
    )
    return status


def _redacted(url: str) -> str:
    """Adres do logu bez tokena: ostatni segment ścieżki dłuższy niż 16 znaków zastąpiony gwiazdkami."""
    head, _, last = url.rstrip("/").rpartition("/")
    return f"{head}/***" if len(last) > 16 else url
