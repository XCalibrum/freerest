"""Endpointy usług: ścieżka (normalizacja, kolizje), tworzenie/odczyt/zmiana/usuwanie, tryby awarii (W5)."""

from typing import Any

from sqlalchemy import select

from app.core.errors import DomainError, ValidationFailed
from app.core.text import slugify
from modules.systems.faults import (
    FAULT_DEFAULTS,
    FAULT_MODES,
    FAULT_VALUE_FIELDS,
    http_status,
    validate_endpoint_fault,
)
from modules.systems.models import EndpointDef, ServiceDef
from modules.systems.service import _apply_service_patch, get_service


async def _check_path_free(
    session: Any, service: ServiceDef, method: str, path: str, exclude_id: str = ""
) -> None:
    """Ten sam szablon ścieżki w jednej usłudze to kolizja: dyspozytor nie wiedziałby, który zwrócić.

    Dla SOAP metoda jest zawsze POST, więc liczy się sama nazwa operacji."""
    for ep in await list_endpoints(session, service.id):
        if ep.id == exclude_id:
            continue
        if ep.path == path and (service.type == "soap" or ep.method == method):
            raise DomainError(
                "systems.path_taken",
                f"{ep.method} {ep.path} już istnieje w usłudze „{service.slug}”.",
                status=409,
            )


def _norm_path(service: ServiceDef, raw: str) -> str:
    """Ścieżka REST zawsze zaczyna się od „/”, bo tak powstaje adres mocka; SOAP to nazwa operacji."""
    path = str(raw).strip()
    if service.type != "soap" and path and not path.startswith("/"):
        path = "/" + path
    return path


async def create_endpoint(
    session: Any,
    owner_id: str,
    service_id: str,
    body: dict[str, Any],
    *,
    managed_object: str = "",
    force: bool = False,
) -> EndpointDef:
    service = await get_service(session, service_id)
    if service.managed_object and not force:
        raise DomainError(
            "systems.readonly",
            "Usługa wygenerowana dla obiektu jest tylko do podglądu.",
            status=403,
        )
    method = str(body.get("method", "POST")).upper()
    path = _norm_path(service, str(body.get("path", "")))
    if not path:
        raise ValidationFailed(["endpoint musi mieć ścieżkę albo nazwę operacji"])
    await _check_path_free(session, service, method, path)
    endpoint = EndpointDef(
        service_id=service.id,
        method=method,
        path=path,
        spec_json=dict(body.get("spec", {})),
        managed_object=slugify(managed_object),
        owner_id=owner_id,
    )
    endpoint.spec_json.setdefault("auth", {})
    validate_endpoint_fault(endpoint.spec_json)
    session.add(endpoint)
    await session.commit()
    return endpoint


async def list_endpoints(session: Any, service_id: str) -> list[EndpointDef]:
    return list(
        await session.scalars(
            select(EndpointDef)
            .where(EndpointDef.service_id == service_id)
            .order_by(EndpointDef.path)
        )
    )


async def get_endpoint(session: Any, endpoint_id: str) -> EndpointDef:
    endpoint = await session.get(EndpointDef, endpoint_id)
    if endpoint is None:
        raise DomainError("systems.endpoint_not_found", "Endpoint nie istnieje.", status=404)
    return endpoint


async def update_endpoint(
    session: Any, endpoint_id: str, body: dict[str, Any], *, force: bool = False
) -> EndpointDef:
    endpoint = await get_endpoint(session, endpoint_id)
    service = await get_service(session, endpoint.service_id)
    if (endpoint.managed_object or service.managed_object) and not force:
        raise DomainError(
            "systems.readonly",
            "Endpoint wygenerowany dla obiektu jest tylko do podglądu.",
            status=403,
        )
    method = str(body["method"]).upper() if "method" in body else endpoint.method
    path = _norm_path(service, str(body["path"])) if "path" in body else endpoint.path
    if "method" in body or "path" in body:
        await _check_path_free(session, service, method, path, exclude_id=endpoint.id)
    endpoint.method = method
    endpoint.path = path
    if "spec" in body:
        validate_endpoint_fault(dict(body["spec"]))
        endpoint.spec_json = dict(body["spec"])
    await session.commit()
    return endpoint


_FAULT_KEYS = (
    "fault_mode",
    "fault_enabled",
    "fault_status",
    "fault_code",
    "fault_message",
    "fault_delay",
    "fault_body",
    "fault_presets",
    "error_template",
)


async def set_service_fault(session: Any, service_id: str, patch: dict[str, Any]) -> ServiceDef:
    """Przełącznik awarii działa także na usługach tylko do podglądu (wygenerowanych)."""
    service = await get_service(session, service_id)
    _apply_service_patch(service, {k: v for k, v in patch.items() if k in _FAULT_KEYS})
    await session.commit()
    return service


async def set_endpoint_fault(session: Any, endpoint_id: str, fault: dict[str, Any]) -> EndpointDef:
    """Tryb awarii pojedynczego endpointu (`{"mode": "ok"}` wyłącza); bez blokady readonly.

    Każdy tryb ma własne wartości: wchodzące `status` itd. zapisują preset trybu,
    aktywne pola `spec.fault` go odzwierciedlają (domyślne trybu gdy preset pusty).
    """
    endpoint = await get_endpoint(session, endpoint_id)
    mode = str(fault.get("mode", "ok"))
    spec = dict(endpoint.spec_json or {})
    if mode == "ok":
        # wyłączenie awarii zostawia wartości per tryb, żeby przełączać bez ponownego wpisywania
        presets = (spec.get("fault") or {}).get("presets") or {}
        if presets:
            spec["fault"] = {"mode": "ok", "presets": presets}
        else:
            spec.pop("fault", None)
    else:
        if mode not in FAULT_MODES:
            raise ValidationFailed([f"fault.mode: jedno z {', '.join(FAULT_MODES)}"])
        presets = dict((spec.get("fault") or {}).get("presets") or {})
        preset = dict(presets.get(mode) or {})
        for name in FAULT_VALUE_FIELDS:
            value = fault.get(name)
            if value not in (None, ""):
                preset[name] = value
        # status numeryczny: walidujemy przed zapisem, żeby złe znaczenie nie utknęło w preset
        if preset.get("status") is not None:
            http_status(preset.get("status"), FAULT_DEFAULTS.get(mode, (200, "", ""))[0])
        presets[mode] = preset
        status, code, message = FAULT_DEFAULTS.get(mode, (200, "", ""))
        spec["fault"] = {
            "mode": mode,
            "status": http_status(preset.get("status") or status, status),
            "code": str(preset.get("code") or code),
            "message": str(preset.get("message") or message),
            "delay": str(preset.get("delay") or ""),
            "body": str(preset.get("body") or ""),
            "presets": presets,
        }
    endpoint.spec_json = spec
    await session.commit()
    return endpoint


async def delete_endpoint(session: Any, endpoint_id: str, *, force: bool = False) -> None:
    endpoint = await session.get(EndpointDef, endpoint_id)
    if endpoint is not None:
        service = await get_service(session, endpoint.service_id)
        if (endpoint.managed_object or service.managed_object) and not force:
            raise DomainError(
                "systems.readonly",
                "Endpoint wygenerowany dla obiektu jest tylko do podglądu.",
                status=403,
            )
        await session.delete(endpoint)
        await session.commit()
