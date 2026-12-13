"""Silnik OpenHands: pętla agenta dla każdego serwera z API zgodnym z OpenAI (chmura albo lokalny).

SDK działa w osobnym procesie (`backend/openhands_worker/worker.py`) i osobnym środowisku Pythona
(`backend/.venv-openhands`), bo ma dużo zależności. Agent dostaje wyłącznie narzędzia MCP freeresta."""

import asyncio
import json
import os
from pathlib import Path
from typing import Any

import httpx

from app.core import outbound
from app.core.config import get_settings
from app.core.errors import DomainError
from modules.agent.config import api_key
from modules.agent.engines.base import Event, Job, Status
from modules.agent.engines.process import Command, capture

BACKEND = Path(__file__).resolve().parents[3]
WORKER = BACKEND / "openhands_worker" / "worker.py"
MAX_STEPS = 150
MODELS_TIMEOUT = 10.0
_KINDS = {"delta", "thinking", "text", "tool", "tool_result", "result"}


def locate() -> str | None:
    configured = get_settings().agent_openhands_python
    inside = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    path = Path(configured) if configured else BACKEND / ".venv-openhands" / inside
    return str(path) if path.is_file() else None


def _detect() -> Status:
    path = locate()
    if path is None:
        return Status(
            False, problem="Zainstaluj OpenHands na komputerze z freerestem: npm run setup:agent."
        )
    code, out = capture(
        [path, "-c", "import importlib.metadata as m; print(m.version('openhands-sdk'))"]
    )
    if code != 0:
        return Status(
            False,
            problem="Instalacja OpenHands jest niepełna. Uruchom ponownie: npm run setup:agent.",
        )
    return Status(True, out.strip())


class OpenHands:
    efforts = ("none", "low", "medium", "high", "xhigh")

    async def models(self, cfg: dict[str, Any]) -> list[str]:
        """`GET {adres}/models`, jak w API OpenAI."""
        if not cfg["api_base_url"]:
            return []
        key = api_key(cfg)
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        try:
            async with outbound.client(timeout=MODELS_TIMEOUT) as client:
                response = await client.get(f"{cfg['api_base_url']}/models", headers=headers)
        except (httpx.HTTPError, outbound.OutboundDenied) as exc:
            raise DomainError("agent.models", "Serwer modelu nie odpowiada.", 502) from exc
        if response.status_code in (401, 403):
            raise DomainError("agent.models", "Serwer modelu odrzucił klucz API.", 502)
        try:
            rows = response.json()["data"]
            return sorted({str(row["id"]) for row in rows})
        except (ValueError, KeyError, TypeError) as exc:
            raise DomainError("agent.models", "Serwer nie podaje listy modeli.", 502) from exc

    async def status(self, cfg: dict[str, Any]) -> Status:
        found = await asyncio.to_thread(_detect)
        if not found.ready:
            return found
        if not cfg["api_base_url"] or not cfg["api_model"]:
            return Status(False, found.version, "Podaj adres API i nazwę modelu.")
        return found

    def command(self, job: Job) -> Command:
        path = locate()
        if path is None:
            raise FileNotFoundError("openhands")
        job.state_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "model": job.model,
            "effort": job.effort,
            "base_url": job.api_base_url,
            "api_key": job.api_key,
            "system_prompt": job.system_prompt,
            "session_id": job.session_id,
            "state_dir": str(job.state_dir),
            "workdir": str(job.workdir),
            "mcp_url": job.mcp_url,
            "mcp_token": job.mcp_token,
            "images": [str(p) for p in job.images],
            "max_steps": MAX_STEPS,
        }
        job.secret_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return Command(
            [path, str(WORKER), str(job.secret_file)],
            job.prompt,
            {
                "OPENHANDS_SUPPRESS_BANNER": "1",
                "PYTHONUTF8": "1",
            },  # SDK czyta swój stan bez podania kodowania,
        )

    def parse(self, line: str) -> list[Event]:
        """Proces roboczy wypisuje zdarzenia od razu w naszym kształcie: `{"kind", "data"}`."""
        try:
            data = json.loads(line)
        except ValueError:
            return []
        if not isinstance(data, dict) or data.get("kind") not in _KINDS:
            return []
        return [Event(str(data["kind"]), data.get("data") or {})]
