"""Uruchomienie silnika jako procesu: prompt na stdin, zdarzenia liniami ze stdout, pewne zamknięcie.

Proces działa w wątkach (`subprocess.Popen`), bo pętla asyncio uvicorna z `--reload` na Windows
nie obsługuje procesów potomnych."""

import asyncio
import os
import signal
import subprocess
import sys
import threading
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

# zmienne sesji, w której mógł wystartować sam freerest: silnik ma zacząć od zera
_SESSION_ENV = {
    "CLAUDECODE",
    "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_CODE_SSE_PORT",
    "CLAUDE_CODE_SESSION_ID",
}


@dataclass(frozen=True)
class Command:
    argv: list[str]
    stdin: str
    env: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Exit:
    reason: str  # done | cancelled | timeout | not_started
    code: int | None = None
    stderr: str = ""


def child_env(extra: dict[str, str]) -> dict[str, str]:
    """Środowisko bez konfiguracji freeresta (klucz szyfrowania, hasła brokerów)."""
    kept = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith("FREEREST_") and k.upper() not in _SESSION_ENV
    }
    return {**kept, **extra}


def _spawn(command: Command, cwd: Path) -> subprocess.Popen[str]:
    return subprocess.Popen(  # noqa: S603 — program z konfiguracji serwera, bez powłoki
        command.argv,
        cwd=cwd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=child_env(command.env),
        start_new_session=sys.platform != "win32",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _kill_tree(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(  # noqa: S603
            ["taskkill", "/pid", str(proc.pid), "/T", "/F"],  # noqa: S607
            capture_output=True,
            check=False,
        )
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            return


async def run(
    command: Command,
    cwd: Path,
    on_line: Callable[[str], Awaitable[None]],
    cancel: asyncio.Event,
    timeout: float,
) -> Exit:
    loop = asyncio.get_running_loop()
    lines: asyncio.Queue[str | None] = asyncio.Queue()
    errors: deque[str] = deque(maxlen=40)
    try:
        proc = await asyncio.to_thread(_spawn, command, cwd)
    except OSError as exc:
        return Exit("not_started", stderr=type(exc).__name__)

    def post(line: str | None) -> None:
        try:
            loop.call_soon_threadsafe(lines.put_nowait, line)
        except RuntimeError:  # pętla już zamknięta (zatrzymanie serwera)
            return

    def feed() -> None:
        assert proc.stdin is not None
        try:
            proc.stdin.reconfigure(newline="\n")  # type: ignore[attr-defined]
            proc.stdin.write(command.stdin)
            proc.stdin.close()
        except OSError:  # proces skończył się, zanim przeczytał wejście
            return

    def pump() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            post(line)
        post(None)

    def drain() -> None:
        assert proc.stderr is not None
        errors.extend(proc.stderr)

    threads = [threading.Thread(target=t, daemon=True) for t in (feed, pump, drain)]
    for thread in threads:
        thread.start()

    async def consume() -> None:
        while (line := await lines.get()) is not None:
            await on_line(line)

    reader = asyncio.create_task(consume())
    stopper = asyncio.create_task(cancel.wait())
    try:
        await asyncio.wait({reader, stopper}, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
        reason = "done" if reader.done() else "cancelled" if stopper.done() else "timeout"
        if reader.done():
            reader.result()  # błąd obsługi zdarzenia nie może zniknąć
    finally:
        reader.cancel()
        stopper.cancel()
        # także przy anulowaniu zadania: proces nie może zostać sierotą
        if proc.poll() is None:
            try:
                await asyncio.wait_for(
                    asyncio.to_thread(proc.wait, 5), 6
                ) if reader.done() else None
            except (TimeoutError, subprocess.TimeoutExpired):
                pass
            await asyncio.shield(asyncio.to_thread(_kill_tree, proc))
    code = await asyncio.to_thread(proc.wait)
    await asyncio.to_thread(threads[2].join, 2)
    return Exit(reason, code, "".join(errors)[-4000:])


def capture(argv: list[str], timeout: float = 20.0) -> tuple[int | None, str]:
    """Krótkie polecenie diagnostyczne: (kod, stdout)."""
    try:
        done = subprocess.run(  # noqa: S603
            argv,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            env=child_env({}),
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None, ""
    return done.returncode, done.stdout
