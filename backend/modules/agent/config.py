"""Konfiguracja agenta: wybrany silnik, model, dostęp do narzędzi. Zapis w ustawieniach aplikacji."""

import json
from typing import Any
from urllib.parse import urlsplit

from app.core import crypto
from app.core.errors import ValidationFailed
from modules.agent.toolset import GROUPS, tools_for
from modules.appsettings import AppSetting

KEY = "agent"
_SEAL = "agent-api-key"
ENGINES: dict[str, str] = {
    "claude-cli": "Claude CLI",
    "openhands": "API zgodne z OpenAI (OpenHands)",
}
DEFAULTS: dict[str, Any] = {
    "engine": "",  # pusty = agent wyłączony
    "claude_model": "",  # pusty = domyślny model CLI
    "api_base_url": "",
    "api_model": "",
    "api_key": None,  # zaszyfrowany
    "effort": "",  # poziom myślenia, pusty = domyślny silnika
    "tool_groups": list(GROUPS),
    "timeout_minutes": 30,
    "instructions": "",
}
_TEXTS = {"claude_model": 200, "api_model": 200, "effort": 20, "instructions": 8000}


async def load(session: Any) -> dict[str, Any]:
    row = await session.get(AppSetting, KEY)
    stored = json.loads(row.value) if row and row.value else {}
    return {**DEFAULTS, **{k: v for k, v in stored.items() if k in DEFAULTS}}


def public(cfg: dict[str, Any]) -> dict[str, Any]:
    """Widok dla UI: bez klucza API, sama informacja, czy jest."""
    return {
        **{k: v for k, v in cfg.items() if k != "api_key"},
        "has_api_key": cfg["api_key"] is not None,
        "engines": [{"key": k, "label": v} for k, v in ENGINES.items()],
        "groups": [
            {"key": k, "label": v, "tools": sum(t.group == k for t in tools_for([k]))}
            for k, v in GROUPS.items()
        ],
    }


def api_key(cfg: dict[str, Any]) -> str:
    return str(crypto.unseal(cfg["api_key"], _SEAL) or "") if cfg["api_key"] else ""


def model_of(cfg: dict[str, Any]) -> str:
    return str(cfg["claude_model"] if cfg["engine"] == "claude-cli" else cfg["api_model"])


def with_choice(cfg: dict[str, Any], engine: str, model: str, effort: str) -> dict[str, Any]:
    """Ustawienia z wyborem rozmowy. Wybór zrobiony dla innego silnika nie obowiązuje."""
    if engine != cfg["engine"]:
        return cfg
    field = "claude_model" if engine == "claude-cli" else "api_model"
    return {**cfg, field: model or cfg[field], "effort": effort or cfg["effort"]}


def _origin(url: str) -> tuple[str, str]:
    parts = urlsplit(url)
    return parts.scheme, parts.netloc


async def save(session: Any, patch: dict[str, Any]) -> dict[str, Any]:
    cfg = await load(session)
    before, stored_engine = str(cfg["api_base_url"]), cfg["engine"]
    issues: list[str] = []
    if "engine" in patch:
        cfg["engine"] = str(patch["engine"] or "")
        if cfg["engine"] != stored_engine:
            cfg["effort"] = ""  # każdy silnik ma własne poziomy
        if cfg["engine"] and cfg["engine"] not in ENGINES:
            issues.append(f"engine: jedno z {', '.join(ENGINES)} albo puste")
    for name, limit in _TEXTS.items():
        if name in patch:
            cfg[name] = str(patch[name] or "").strip()
            if len(cfg[name]) > limit:
                issues.append(f"{name}: najwyżej {limit} znaków")
    if cfg["claude_model"].startswith("-"):
        issues.append("claude_model: niepoprawna nazwa modelu")
    if "api_base_url" in patch:
        cfg["api_base_url"] = str(patch["api_base_url"] or "").strip().rstrip("/")
        parts = urlsplit(cfg["api_base_url"])
        if cfg["api_base_url"] and (parts.scheme not in ("http", "https") or not parts.hostname):
            issues.append("api_base_url: adres http:// albo https://")
        # klucz należy do jednego serwera: po zmianie adresu nie może polecieć gdzie indziej
        if _origin(before) != _origin(cfg["api_base_url"]):
            cfg["api_key"] = None
    if "api_key" in patch:
        value = str(patch["api_key"] or "").strip()
        cfg["api_key"] = crypto.seal(value, _SEAL) if value else None
    if "tool_groups" in patch:
        wanted = patch["tool_groups"] if isinstance(patch["tool_groups"], list) else []
        cfg["tool_groups"] = [g for g in GROUPS if g in wanted]
    if "timeout_minutes" in patch:
        try:
            cfg["timeout_minutes"] = int(patch["timeout_minutes"])
        except (TypeError, ValueError):
            cfg["timeout_minutes"] = 0
        if not 1 <= cfg["timeout_minutes"] <= 240:
            issues.append("timeout_minutes: od 1 do 240")
    if issues:
        raise ValidationFailed(issues, "Popraw ustawienia agenta.")
    row = await session.get(AppSetting, KEY)
    value = json.dumps(cfg, ensure_ascii=False)
    if row is None:
        session.add(AppSetting(key=KEY, value=value))
    else:
        row.value = value
    await session.commit()
    return cfg
