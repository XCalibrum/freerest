"""Tryby awarii usługi i endpointu (W5): wartości dopuszczalne, domyślne odpowiedzi,
wartości per tryb (preset). Aktywne płaskie pola odzwierciedlają zaznaczony tryb."""

from typing import Any

from app.core.errors import ValidationFailed

# zachowanie: odpowiedź od razu („respond”), po czekaniu („hang”), zerwanie („drop”),
# zwykła obsługa z dodatkowym opóźnieniem („slow”)
FAULT_MODES = ("ok", "unavailable", "timeout", "reset", "slow", "error", "bad_request")
FAULT_DEFAULTS: dict[str, tuple[int, str, str]] = {
    "unavailable": (503, "service.unavailable", "Usługa niedostępna."),
    "timeout": (504, "service.timeout", "Usługa nie odpowiedziała w czasie."),
    "error": (500, "service.error", "Wewnętrzny błąd usługi."),
    "bad_request": (400, "service.bad_request", "Niepoprawne żądanie."),
}
FAULT_DEFAULT_DELAY = {"timeout": "30000", "slow": "3000"}
# pola wartości jednego trybu; klucz API to `fault_<pole>` (usługa) albo samo `<pole>` (endpoint)
FAULT_VALUE_FIELDS = ("status", "code", "message", "delay", "body")


def http_status(value: Any, fallback: int) -> int:
    """Status HTTP z zapisu: liczba 100-599 albo czytelny błąd (zamiast crashu na `int()`)."""
    try:
        status = int(str(value).strip())
    except ValueError:
        raise ValidationFailed([f"status HTTP: liczba 100-599 (domyślnie {fallback})"]) from None
    if not 100 <= status <= 599:
        raise ValidationFailed([f"status HTTP: liczba 100-599 (domyślnie {fallback})"])
    return status


def current_mode(service: Any) -> str:
    """Aktywny tryb awarii; stary przełącznik `fault_enabled` bez trybu = „unavailable”."""
    return service.fault_mode or ("unavailable" if service.fault_enabled else "ok")


def apply_fault(service: Any, patch: dict[str, Any]) -> None:
    """Tryb awarii usługi i wartości per tryb.

    Każdy tryb ma własne wartości w `fault_presets[tryb]`; aktywne płaskie pola
    (`fault_status` itd.) odzwierciedlają zaznaczony tryb, żeby stare API, paczki i eksport
    widziały spójny obraz. Reguły zapisu:
    - `fault_presets` w payloadu jest autorytatywne (pełna mapa; paczki niosą flat + mapę)
      i wtedy płaskie pola nie zasiewają presetu,
    - płaskie `fault_*` (bez mapy) zapisują preset zaznaczonego trybu — UI wysyła tylko pola,
      które zmieniło, nigdy pełnego stanu,
    - zmiana `fault_mode` sama w sobie nic nie zapisuje — wartości trybu są odczytywane
      z jego presetu (albo domyślnych).
    """
    mode = current_mode(service)
    if "fault_mode" in patch:
        mode = str(patch["fault_mode"] or "ok")
        if mode not in FAULT_MODES:
            raise ValidationFailed([f"fault_mode: jedno z {', '.join(FAULT_MODES)}"])
    elif "fault_enabled" in patch:
        mode = "unavailable" if bool(patch["fault_enabled"]) else "ok"
    service.fault_enabled = mode != "ok"
    # „ok” zapisujemy jako pusty tryb (stary przełącznik bez trybu znaczył dokładnie tyle)
    service.fault_mode = "" if mode == "ok" else mode

    presets = dict(service.fault_presets or {})
    saved = patch.get("fault_presets")
    if saved is not None:
        # pełna mapa w payloadu — autorytatywna
        if isinstance(saved, dict):
            for m, p in saved.items():
                if m in FAULT_MODES and isinstance(p, dict):
                    presets[m] = {
                        **presets.get(m, {}),
                        **{k: v for k, v in p.items() if k in FAULT_VALUE_FIELDS},
                    }
    else:
        # wartości podane wprost: do presetu trybu (albo „unavailable”, gdy awaria wyłączona)
        own = {
            name: patch[f"fault_{name}"] for name in FAULT_VALUE_FIELDS if f"fault_{name}" in patch
        }
        if own:
            target = mode if mode != "ok" else "unavailable"
            presets[target] = {**presets.get(target, {}), **own}
        # dziedzictwo W7: własne wartości w płaskich polach, jeszcze bez presetów — zostają trybowi
        if (
            mode != "ok"
            and not presets
            and (service.fault_status, service.fault_code, service.fault_message)
            not in FAULT_DEFAULTS.values()
        ):
            presets[mode] = {
                "status": service.fault_status,
                "code": service.fault_code,
                "message": service.fault_message,
                **{
                    name: str(getattr(service, f"fault_{name}") or "")
                    for name in ("delay", "body")
                    if getattr(service, f"fault_{name}")
                },
            }
    service.fault_presets = presets

    if mode == "ok":
        return
    preset = presets.get(mode) or {}
    status, code, message = FAULT_DEFAULTS.get(mode, (200, "", ""))
    service.fault_status = http_status(preset.get("status") or status, status)
    service.fault_code = str(preset.get("code") or code)
    service.fault_message = str(preset.get("message") or message)
    service.fault_delay = str(preset.get("delay") or "")
    service.fault_body = str(preset.get("body") or "")


def validate_endpoint_fault(spec: dict[str, Any]) -> None:
    raw = spec.get("fault")
    if raw in (None, {}):
        return
    if not isinstance(raw, dict) or str(raw.get("mode", "ok")) not in FAULT_MODES:
        raise ValidationFailed([f"fault.mode: jedno z {', '.join(FAULT_MODES)}"])
    presets = raw.get("presets")
    if presets is not None and not (
        isinstance(presets, dict)
        and all(
            str(m) in FAULT_MODES
            and isinstance(p, dict)
            and all(k in FAULT_VALUE_FIELDS for k in p)
            for m, p in presets.items()
        )
    ):
        raise ValidationFailed(
            f"fault.presets: tryb → {{status, code, message, delay, body}}; tryby: {', '.join(FAULT_MODES)}"
        )
    if str(raw.get("mode", "ok")) == "ok":
        return
    if raw.get("status") is not None:
        http_status(raw.get("status"), 200)
    for p in (presets if isinstance(presets, dict) else {}).values():
        if isinstance(p, dict) and p.get("status") is not None:
            http_status(p.get("status"), 200)
