"""Encje: SystemDef, ServiceDef i EndpointDef z konfiguracją endpointu."""

from typing import Any

from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column

from modules.identity import Owned


class SystemDef(Owned):
    """Kategoria mocków: zgrupowane usługi należące do jednego systemu."""

    __tablename__ = "system_defs"

    slug: Mapped[str] = mapped_column(unique=True, index=True)
    name: Mapped[str] = mapped_column()
    description: Mapped[str] = mapped_column(default="")
    folder: Mapped[str] = mapped_column(default="")
    # system wystawiony agentom AI jako serwer MCP (D41)
    mcp_enabled: Mapped[bool] = mapped_column(default=False)
    # wyłączone z MCP: "service:{slug}", "topic:{slug}", "queue:{slug}" (nowe usługi są włączone)
    mcp_excluded: Mapped[list[str]] = mapped_column(JSON, default=list)

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "slug": self.slug,
            "name": self.name,
            "description": self.description,
            "folder": self.folder,
            "mcp_enabled": bool(self.mcp_enabled),
            "mcp_excluded": list(self.mcp_excluded or []),
        }


class ServiceDef(Owned):
    """Mock usługi: typ (rest|soap), delay i przełączniki awarii."""

    __tablename__ = "service_defs"

    system_id: Mapped[str] = mapped_column(index=True)
    slug: Mapped[str] = mapped_column(index=True)
    type: Mapped[str] = mapped_column(default="rest")
    description: Mapped[str] = mapped_column(default="")
    # delay: "" bez, "200" stały, "100-300" losowy z zakresu ms
    delay: Mapped[str] = mapped_column(default="")
    fault_enabled: Mapped[bool] = mapped_column(default=False)
    fault_status: Mapped[int] = mapped_column(default=503)
    fault_code: Mapped[str] = mapped_column(default="service.unavailable")
    fault_message: Mapped[str] = mapped_column(default="Usługa niedostępna.")
    # W5: ok|unavailable|timeout|reset|slow|error; pusty = wg `fault_enabled` (zgodność wstecz)
    fault_mode: Mapped[str] = mapped_column(default="")
    fault_delay: Mapped[str] = mapped_column(default="")
    # własne ciało odpowiedzi awarii (JSON z bindingami {{error.*}}); puste = standardowe {"error": ...}
    fault_body: Mapped[str] = mapped_column(default="")
    # wartości per tryb awarii: {tryb: {status, code, message, delay, body}}; puste pole = domyślne trybu
    fault_presets: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # szablon każdej odpowiedzi błędu REST tej usługi (walidacja, reguły, awarie); puste = {"error": ...}
    error_template: Mapped[str] = mapped_column(default="")
    auth_fault_enabled: Mapped[bool] = mapped_column(default=False)
    auth_fault_status: Mapped[int] = mapped_column(default=401)
    auth_fault_code: Mapped[str] = mapped_column(default="auth.unavailable")
    auth_fault_message: Mapped[str] = mapped_column(default="Uwierzytelnianie niedostępne.")
    counter: Mapped[int] = mapped_column(default=0)
    managed_object: Mapped[str] = mapped_column(default="", index=True)

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "slug": self.slug,
            "type": self.type,
            "description": self.description,
            "delay": self.delay,
            "fault_enabled": self.fault_enabled,
            "fault_mode": self.fault_mode or ("unavailable" if self.fault_enabled else "ok"),
            "fault_delay": self.fault_delay,
            "fault_status": self.fault_status,
            "fault_code": self.fault_code,
            "fault_message": self.fault_message,
            "fault_body": self.fault_body,
            "fault_presets": self.fault_presets or {},
            "error_template": self.error_template,
            "auth_fault_enabled": self.auth_fault_enabled,
            "auth_fault_status": self.auth_fault_status,
            "auth_fault_code": self.auth_fault_code,
            "auth_fault_message": self.auth_fault_message,
            "managed_object": self.managed_object,
            "readonly": bool(self.managed_object),
        }


class EndpointDef(Owned):
    """Endpoint mocka: metoda, ścieżka (albo operacja SOAP) i pełna konfiguracja w spec_json."""

    __tablename__ = "endpoint_defs"

    service_id: Mapped[str] = mapped_column(index=True)
    method: Mapped[str] = mapped_column(default="POST")
    path: Mapped[str] = mapped_column(default="")
    spec_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    managed_object: Mapped[str] = mapped_column(default="", index=True)

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "service_id": self.service_id,
            "method": self.method,
            "path": self.path,
            "spec": self.spec_json,
            "managed_object": self.managed_object,
            "readonly": bool(self.managed_object),
        }
