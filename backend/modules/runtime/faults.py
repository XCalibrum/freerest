"""Stany awarii usługi i endpointu (W5): dostępna, niedostępna, timeout, zerwane połączenie,
opóźniona, permanentny błąd. Endpoint z własnym trybem wygrywa z usługą w stanie „ok”."""

import asyncio
from dataclasses import dataclass
from typing import Any

from modules.runtime.interp import parse_delay_seconds
from modules.systems import FAULT_DEFAULT_DELAY, FAULT_DEFAULTS, FAULT_MODES, current_mode


@dataclass
class Fault:
    mode: str
    status: int
    code: str
    message: str
    delay: str
    body: str = ""

    @property
    def wait_seconds(self) -> float:
        return parse_delay_seconds(self.delay or FAULT_DEFAULT_DELAY.get(self.mode, ""))


def _status(value: Any, fallback: int) -> int:
    """Status z zapisu: zła wartość (stare dane) nie może rzucić błędu na serwerze."""
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return fallback


def service_fault(service: Any) -> Fault:
    """Tryb usługi z jego presetem; płaskie pola to obraz zaznaczanego trybu, a domyślne trybu — dno."""
    mode = current_mode(service)
    preset = (service.fault_presets or {}).get(mode) or {}
    status = FAULT_DEFAULTS.get(mode, (200, "", ""))[0]
    return Fault(
        mode,
        _status(preset.get("status") or service.fault_status, status),
        str(preset.get("code") or service.fault_code),
        str(preset.get("message") or service.fault_message),
        str(preset.get("delay") or service.fault_delay or ""),
        str(preset.get("body") or service.fault_body or ""),
    )


def endpoint_fault(spec: dict[str, Any]) -> Fault | None:
    raw = spec.get("fault") or {}
    mode = str(raw.get("mode", "ok"))
    if mode not in FAULT_MODES or mode == "ok":
        return None
    preset = (raw.get("presets") or {}).get(mode) or {}
    status, code, message = FAULT_DEFAULTS.get(mode, (200, "", ""))
    return Fault(
        mode,
        _status(preset.get("status") or raw.get("status"), status),
        str(preset.get("code") or raw.get("code") or code),
        str(preset.get("message") or raw.get("message") or message),
        str(preset.get("delay") or raw.get("delay") or ""),
        str(preset.get("body") or raw.get("body") or ""),
    )


def effective(service: Any, spec: dict[str, Any] | None) -> Fault | None:
    """Awaria do zastosowania: usługa w trybie ≠ ok wygrywa, inaczej tryb endpointu."""
    svc = service_fault(service)
    if svc.mode != "ok":
        return svc
    return endpoint_fault(spec or {})


async def apply_wait(fault: Fault) -> None:
    if fault.mode in ("timeout", "slow", "reset"):
        await asyncio.sleep(fault.wait_seconds if fault.mode != "reset" else 0)
