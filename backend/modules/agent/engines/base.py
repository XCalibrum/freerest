"""Wspólny opis silnika: zadanie, zdarzenia i stan gotowości."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from modules.agent.engines.process import Command


@dataclass(frozen=True)
class Event:
    """`delta` (kawałek tekstu), `thinking` (model myśli), `text`, `tool`, `tool_result` albo `result` (koniec)."""

    kind: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Job:
    prompt: str
    system_prompt: str
    session_id: str
    resume: bool
    model: str
    workdir: Path  # katalog rozmowy: jedyne miejsce, które silnik widzi na dysku
    secret_file: Path  # poza katalogiem rozmowy, usuwany po odpowiedzi
    state_dir: Path
    mcp_url: str
    mcp_token: str
    effort: str = ""  # poziom myślenia, pusty = domyślny silnika
    images: list[Path] = field(default_factory=list)
    api_base_url: str = ""
    api_key: str = ""
    timeout_seconds: int = 1800


@dataclass(frozen=True)
class Status:
    ready: bool
    version: str = ""
    problem: str = ""  # co zrobić, zdanie dla człowieka

    def public(self) -> dict[str, Any]:
        return {"ready": self.ready, "version": self.version, "problem": self.problem}


class Engine(Protocol):
    efforts: tuple[str, ...]  # poziomy myślenia od najniższego

    async def models(self, cfg: dict[str, Any]) -> list[str]:
        """Modele do wyboru. Nieosiągalny serwer to `DomainError` z powodem."""
        ...

    async def status(self, cfg: dict[str, Any]) -> Status: ...

    def command(self, job: Job) -> Command: ...

    def parse(self, line: str) -> list[Event]: ...
