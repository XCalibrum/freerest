"""Silnik Claude CLI: tryb `-p`, strumień `stream-json`, narzędzia tylko z serwera MCP freeresta.

Z narzędzi wbudowanych zostaje `Read` ograniczony do katalogu rozmowy (obrazy i PDF z załączników).
Bez powłoki, zapisu plików, internetu, ustawień i serwerów MCP użytkownika serwera."""

import asyncio
import json
import re
import shutil
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from modules.agent.engines.base import Event, Job, Status
from modules.agent.engines.process import Command, capture

SERVER = "freerest"
PREFIX = f"mcp__{SERVER}__"


def locate() -> str | None:
    configured = get_settings().agent_claude_path
    if configured:
        return configured if Path(configured).is_file() else None
    found = shutil.which("claude")
    if found:
        return found
    for folder in (Path.home() / ".local" / "bin", Path.home() / ".claude" / "local"):
        for name in ("claude.exe", "claude"):
            if (folder / name).is_file():
                return str(folder / name)
    return None


def _detect() -> Status:
    path = locate()
    if path is None:
        return Status(
            False,
            problem="Zainstaluj Claude CLI na komputerze z freerestem i zaloguj je poleceniem claude auth login.",
        )
    code, out = capture([path, "--version"])
    if code != 0:
        return Status(
            False,
            problem="Claude CLI nie odpowiada. Sprawdź na serwerze polecenie claude --version.",
        )
    version = out.split(" ", 1)[0].strip()
    _, out = capture([path, "auth", "status", "--json"])
    try:
        logged = bool(json.loads(out).get("loggedIn"))
    except (ValueError, AttributeError):
        logged = False
    if not logged:
        return Status(
            False, version, "Zaloguj Claude CLI na komputerze z freerestem: claude auth login."
        )
    return Status(True, version)


def _result_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    return "\n".join(
        str(c.get("text", "")) for c in content if isinstance(c, dict) and c.get("type") == "text"
    )


class ClaudeCli:
    efforts = ("low", "medium", "high", "xhigh", "max")

    async def models(self, _: dict[str, Any]) -> list[str]:
        """CLI nie ma polecenia z listą modeli. Aliasy wskazują zawsze najnowszą wersję."""
        return ["haiku", "sonnet", "opus", "fable"]

    async def status(self, _: dict[str, Any]) -> Status:
        return await asyncio.to_thread(_detect)

    def command(self, job: Job) -> Command:
        path = locate()
        if path is None:
            raise FileNotFoundError("claude")
        server = {
            "type": "http",
            "url": job.mcp_url,
            "headers": {"Authorization": f"Bearer {job.mcp_token}"},
        }
        job.secret_file.write_text(json.dumps({"mcpServers": {SERVER: server}}), encoding="utf-8")
        prompt_file = job.secret_file.with_suffix(".prompt.md")
        prompt_file.write_text(job.system_prompt, encoding="utf-8")
        argv = [
            path,
            "-p",
            "--output-format",
            "stream-json",
            "--verbose",
            "--include-partial-messages",
            "--restricted",
            "--strict-mcp-config",
            "--mcp-config",
            str(job.secret_file),
            "--permission-prompts",
            "none",
            "--disable-slash-commands",
            "--tools",
            "Read",
            "--allowedTools",
            f"mcp__{SERVER},Read",
            "--system-prompt-file",
            str(prompt_file),
        ]
        if job.model:
            argv += ["--model", job.model]
        if job.effort:
            argv += ["--effort", job.effort]
        argv += ["--resume" if job.resume else "--session-id", job.session_id]
        prompt = job.prompt
        if job.images:
            names = "\n".join(f"- {p.relative_to(job.workdir).as_posix()}" for p in job.images)
            prompt += f"\n\nObrazy i PDF otwórz narzędziem Read:\n{names}"
        return Command(argv, prompt, {"MCP_TOOL_TIMEOUT": str(job.timeout_seconds * 1000)})

    def parse(self, line: str) -> list[Event]:
        try:
            data = json.loads(line)
        except ValueError:
            return []
        if not isinstance(data, dict) or data.get("parent_tool_use_id"):
            return []
        kind = data.get("type")
        if kind == "stream_event":
            event = data.get("event") or {}
            delta = event.get("delta") or {}
            if event.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
                return [Event("delta", {"text": str(delta.get("text", ""))})]
            block = event.get("content_block") or {}
            if event.get("type") == "content_block_start" and block.get("type") == "thinking":
                return [Event("thinking")]
            return []
        if kind == "result":
            return [
                Event(
                    "result",
                    {"error": bool(data.get("is_error")), "text": str(data.get("result") or "")},
                )
            ]
        message = data.get("message")
        blocks = message.get("content") if isinstance(message, dict) else None
        if kind not in ("assistant", "user") or not isinstance(blocks, list):
            return []
        return [
            e for b in blocks if isinstance(b, dict) and (e := self._block(kind, b)) is not None
        ]

    @staticmethod
    def _block(kind: str, block: dict[str, Any]) -> Event | None:
        what = block.get("type")
        if kind == "assistant" and what == "text" and block.get("text"):
            return Event("text", {"text": str(block["text"])})
        if kind == "assistant" and what == "tool_use":
            args = block.get("input")
            if block.get("name") == "Read" and isinstance(args, dict):
                # ścieżka na serwerze nic użytkownikowi nie mówi
                args = {"file": re.split(r"[\\/]", str(args.get("file_path", "")))[-1]}
            return Event(
                "tool",
                {
                    "id": str(block.get("id", "")),
                    "name": str(block.get("name", "")).removeprefix(PREFIX),
                    "input": args if isinstance(args, dict) else {},
                },
            )
        if kind == "user" and what == "tool_result":
            return Event(
                "tool_result",
                {
                    "id": str(block.get("tool_use_id", "")),
                    "ok": not block.get("is_error"),
                    "text": _result_text(block.get("content")),
                },
            )
        return None
