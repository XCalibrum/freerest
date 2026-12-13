"""Odpowiedzi agenta w toku: uruchomienie silnika, zapis bloków, podgląd na żywo i zatrzymanie."""

import asyncio
import logging
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import select, update

from app.core import db as dbmod
from app.core.config import get_settings
from app.core.db import utcnow
from app.core.errors import DomainError
from modules.agent import config, files, grants, prompt
from modules.agent.engines import REGISTRY, Event, Job
from modules.agent.engines import process as proc
from modules.agent.live import ACTIVE, Run, current, release, reserve
from modules.agent.models import AgentConversation, AgentMessage
from modules.agent.toolset import BY_NAME

__all__ = ["current", "launch", "recover", "release", "reserve", "shutdown", "stop"]

log = logging.getLogger("freerest.agent")
MAX_BLOCK_RESULT = 20_000
HIDDEN_TOOLS = {"ToolSearch"}  # wewnętrzna mechanika silnika, nie praca na freereście
HIDDEN = "***"


def root() -> Path:
    return (Path(get_settings().data_dir) / "agent").resolve()


def workdir(conversation_id: str) -> Path:
    return root() / "rozmowy" / conversation_id


def files_dir(conversation_id: str) -> Path:
    return workdir(conversation_id) / "pliki"


def launch(run: Run, message_id: str) -> None:
    run.message_id = message_id
    run.task = asyncio.create_task(_execute(run))


async def stop(conversation_id: str) -> None:
    """Zatrzymuje odpowiedź i czeka, aż proces silnika się zamknie."""
    run = ACTIVE.get(conversation_id)
    if run is None or run.task is None:
        return
    run.cancel.set()
    await asyncio.wait({run.task}, timeout=15)


async def shutdown() -> None:
    for conversation_id in list(ACTIVE):
        await stop(conversation_id)


async def recover() -> None:
    """Po restarcie: odpowiedzi przerwane razem z serwerem nie mogą wisieć jako trwające."""
    async with dbmod.holder.sessionmaker() as session:
        await session.execute(
            update(AgentMessage)
            .where(AgentMessage.status == "running")
            .values(status="failed", error="Odpowiedź przerwał restart freeresta.")
        )
        await session.commit()
    secrets = root() / "sekrety"
    if secrets.is_dir():
        for leftover in secrets.iterdir():
            leftover.unlink(missing_ok=True)


async def _execute(run: Run) -> None:
    status, error = "failed", "Agent zakończył się błędem."
    try:
        status, error = await _answer(run)
    except DomainError as exc:
        error = exc.message
    except Exception:
        log.exception("Odpowiedź agenta %s zawiodła", run.message_id)
    try:
        await _finish(run, status, error)
    except Exception:
        log.exception("Zapis odpowiedzi agenta %s nie powiódł się", run.message_id)
    finally:
        release(run)
        run.publish("done", {"status": status, "error": error})


async def _answer(run: Run) -> tuple[str, str]:
    async with dbmod.holder.sessionmaker() as session:
        cfg = await config.load(session)
        conversation = await session.get(AgentConversation, run.conversation_id)
        rows = await session.scalars(
            select(AgentMessage)
            .where(AgentMessage.conversation_id == run.conversation_id)
            .order_by(AgentMessage.created_at)
        )
        messages = [m for m in rows if m.id != run.message_id]
    engine = REGISTRY.get(cfg["engine"])
    if engine is None or conversation is None or not messages:
        raise DomainError("agent.off", "Agent jest wyłączony. Wybierz silnik w Ustawieniach.")
    cfg = config.with_choice(cfg, conversation.engine, conversation.model, conversation.effort)
    session_key = cfg["engine"]
    if (
        cfg["engine"] != "claude-cli"
    ):  # stan SDK należy do modelu, CLI zmienia model w trakcie sesji
        session_key += f":{cfg['api_base_url']}:{config.model_of(cfg)}"
    resume = bool(conversation.session_id) and conversation.session_key == session_key
    outcome = await _attempt(
        run, cfg, messages, conversation.session_id if resume else "", session_key
    )
    if resume and outcome[0] == "failed" and not run.blocks:
        # silnik nie ma już tej sesji: nowa, z dotychczasową rozmową w treści
        outcome = await _attempt(run, cfg, messages, "", session_key)
    return outcome


async def _attempt(
    run: Run, cfg: dict[str, Any], messages: list[AgentMessage], resume_id: str, session_key: str
) -> tuple[str, str]:
    engine = REGISTRY[cfg["engine"]]
    question = messages[-1]
    home, attached = workdir(run.conversation_id), files_dir(run.conversation_id)
    secrets = root() / "sekrety"
    attached.mkdir(parents=True, exist_ok=True)
    secrets.mkdir(parents=True, exist_ok=True)
    secret_file = secrets / f"{run.message_id}.json"
    session_id = resume_id or str(uuid.uuid4())
    history = "" if resume_id else prompt.transcript(messages[:-1])
    visual = {*files.IMAGE_TYPES} | ({".pdf"} if cfg["engine"] == "claude-cli" else set())
    token = grants.issue(grants.Grant(run.conversation_id, tuple(cfg["tool_groups"]), attached))
    run.result = None
    try:
        command = engine.command(
            Job(
                prompt=prompt.user_prompt(question.text, question.attachments, history),
                system_prompt=prompt.system_prompt(cfg["instructions"]),
                session_id=session_id,
                resume=bool(resume_id),
                model=config.model_of(cfg),
                effort=cfg["effort"],
                workdir=home,
                secret_file=secret_file,
                state_dir=root() / "openhands",
                mcp_url=_mcp_url(),
                mcp_token=token,
                images=[
                    attached / a["name"]
                    for a in question.attachments
                    if Path(a["name"]).suffix.lower() in visual
                ],
                api_base_url=cfg["api_base_url"],
                api_key=config.api_key(cfg),
                timeout_seconds=cfg["timeout_minutes"] * 60,
            )
        )

        async def on_line(line: str) -> None:
            for event in engine.parse(line):
                await _on_event(run, event)

        done = await proc.run(command, home, on_line, run.cancel, cfg["timeout_minutes"] * 60)
    except FileNotFoundError as exc:
        found = await engine.status(cfg)
        raise DomainError(
            "agent.not_ready", found.problem or "Silnik agenta nie jest zainstalowany."
        ) from exc
    finally:
        grants.revoke(token)
        for leftover in secrets.glob(f"{run.message_id}.*"):
            leftover.unlink(missing_ok=True)
    if run.blocks:  # silnik założył sesję i można ją kontynuować
        await _remember_session(run.conversation_id, session_id, session_key)
    return _verdict(run, done, cfg)


def _mcp_url() -> str:
    settings = get_settings()
    host = settings.bind_host if settings.bind_host not in ("", "0.0.0.0", "::") else "127.0.0.1"  # noqa: S104
    return f"http://{host}:{settings.api_port}/mcp/agent"


def _verdict(run: Run, done: proc.Exit, cfg: dict[str, Any]) -> tuple[str, str]:
    if done.reason == "cancelled":
        return "cancelled", ""
    if done.reason == "timeout":
        return (
            "failed",
            f"Agent nie skończył w {cfg['timeout_minutes']} min. Limit zmienisz w Ustawieniach.",
        )
    if done.reason == "not_started":
        return "failed", "Nie udało się uruchomić silnika agenta. Sprawdź jego instalację."
    result = run.result or {}
    if result and not result.get("error"):
        return "done", ""
    log.warning("Silnik agenta: kod %s, stderr: %s", done.code, done.stderr[-1500:])
    return "failed", str(
        result.get("text") or "Agent zakończył się błędem. Szczegóły są w dzienniku serwera."
    )[:1000]


async def _on_event(run: Run, event: Event) -> None:
    data = event.data
    if event.kind == "thinking":
        run.thinking = True
        run.publish("thinking", {})
        return
    run.thinking = False
    if event.kind == "delta":
        run.partial += data["text"]
        run.publish("delta", {"text": data["text"]})
        return
    if event.kind == "result":
        run.result = data
        if (
            not data.get("error")
            and data.get("text")
            and not any(b["type"] == "text" for b in run.blocks)
        ):
            await _on_event(run, Event("text", {"text": data["text"]}))
        return
    if event.kind == "text":
        run.partial = ""
        run.blocks.append({"type": "text", "text": data["text"]})
        run.put(len(run.blocks) - 1)
    elif event.kind == "tool":
        if data["name"] in HIDDEN_TOOLS:
            return
        run.blocks.append(
            {
                "type": "tool",
                "id": data["id"],
                "name": data["name"],
                "input": visible_input(data["name"], data.get("input") or {}),
                "ok": None,
                "result": "",
            }
        )
        run.put(len(run.blocks) - 1)
    elif event.kind == "tool_result":
        index = next((i for i, b in enumerate(run.blocks) if b.get("id") == data["id"]), None)
        if index is None:
            return
        run.blocks[index] = {
            **run.blocks[index],
            "ok": bool(data["ok"]),
            "result": str(data.get("text") or "")[:MAX_BLOCK_RESULT],
        }
        run.put(index)
    await _save_blocks(run)


def visible_input(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Argumenty do zapisu i podglądu: sekrety zakryte."""
    tool = BY_NAME.get(tool_name)
    hidden = tool.secret if tool else ()
    return {k: HIDDEN if k in hidden else v for k, v in args.items()}


async def _save_blocks(run: Run) -> None:
    async with dbmod.holder.sessionmaker() as session:
        await session.execute(
            update(AgentMessage)
            .where(AgentMessage.id == run.message_id)
            .values(blocks=list(run.blocks))
        )
        await session.commit()


async def _remember_session(conversation_id: str, session_id: str, key: str) -> None:
    async with dbmod.holder.sessionmaker() as session:
        await session.execute(
            update(AgentConversation)
            .where(AgentConversation.id == conversation_id)
            .values(session_id=session_id, session_key=key)
        )
        await session.commit()


async def _finish(run: Run, status: str, error: str) -> None:
    if run.partial.strip():  # zatrzymana w pół zdania: to, co już było widać, zostaje
        run.blocks.append({"type": "text", "text": run.partial})
        run.partial = ""
    blocks = [
        {**b, "ok": False} if b["type"] == "tool" and b["ok"] is None else b for b in run.blocks
    ]
    texts = [b["text"] for b in blocks if b["type"] == "text"]
    async with dbmod.holder.sessionmaker() as session:
        await session.execute(
            update(AgentMessage)
            .where(AgentMessage.id == run.message_id)
            .values(blocks=blocks, text=texts[-1] if texts else "", status=status, error=error)
        )
        await session.execute(
            update(AgentConversation)
            .where(AgentConversation.id == run.conversation_id)
            .values(updated_at=utcnow())
        )
        await session.commit()
