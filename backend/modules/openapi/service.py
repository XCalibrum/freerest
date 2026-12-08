"""Logika importu definicji (OpenAPI JSON/YAML albo WSDL XML) do paczek mocków."""

import re
from typing import Any
from urllib.request import urlopen

from app.core.errors import DomainError, ValidationFailed
from app.core.text import slugify
from modules.openapi.asyncapi import convert_asyncapi
from modules.openapi.converter import convert
from modules.openapi.wsdl import convert_wsdl
from modules.packages import apply_package


def detect_format(definition: str) -> str:
    """`wsdl` (XML), `asyncapi` (klucz `asyncapi`) albo `openapi` (OpenAPI 3.x / Swagger 2.0)."""
    text = definition.lstrip("﻿").lstrip()
    if text.startswith("<"):
        return "wsdl"
    head = text[:4000]
    is_async = '"asyncapi"' in head or re.search(r"^asyncapi\s*:", head, re.MULTILINE)
    return "asyncapi" if is_async else "openapi"


def _fetch_url(url: str) -> str:
    """Pobranie definicji z adresu — w polu „Definicja” można wkleić URL zamiast treści.

    Tylko http(s): `parse_definition` podaje tu wyłącznie adresy, które przeszły ten filtr."""
    from urllib.parse import urlparse

    if urlparse(url).scheme not in ("http", "https"):
        raise DomainError(
            "openapi.bad_format", "Adres definicji musi zaczynać się od http:// albo https://."
        )
    try:
        with urlopen(url, timeout=10) as r:  # noqa: S310 — schemat zweryfikowany powyżej
            return r.read().decode("utf-8")
    except Exception as exc:
        raise DomainError(
            "openapi.bad_format", f"Nie udało się pobrać definicji z {url}: {exc}"
        ) from exc


def parse_definition(definition: str, slug: str) -> dict[str, Any]:
    """Wybór konwertera po treści: WSDL, AsyncAPI albo OpenAPI/Swagger (JSON albo YAML)."""
    text = definition.lstrip("﻿").strip()
    if re.fullmatch(r"https?://\S+", text):  # wklejony adres, nie treść
        definition = _fetch_url(text)
    kind = detect_format(definition)
    if kind == "wsdl":
        return convert_wsdl(definition, slug)
    if kind == "asyncapi":
        return convert_asyncapi(definition, slug)
    return convert(definition, slug)


def preview(definition: str, system_slug: str) -> dict[str, Any]:
    """Podgląd bez zapisu: pokazuje paczkę, jaką dałaby definicja."""
    slug = slugify(system_slug)
    if not slug:
        raise ValidationFailed(["system musi mieć klucz"])
    return parse_definition(definition, slug)


async def import_definition(session: Any, owner_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Konwertuje definicję i stosuje ją jak każdą inną paczkę."""
    slug = slugify(str(body.get("system", "")))
    if not slug:
        raise ValidationFailed(["system musi mieć klucz"])
    pkg = parse_definition(str(body.get("definition", "")), slug)
    if body.get("name"):
        pkg["system"]["name"] = str(body["name"])
    return await apply_package(session, owner_id, pkg)
