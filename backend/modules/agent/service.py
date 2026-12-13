"""Rozmowy z agentem: lista, załączniki i wysłanie wiadomości."""

import asyncio
import shutil
from datetime import timedelta
from typing import Any

from sqlalchemy import delete, select

from app.core.db import utcnow
from app.core.errors import DomainError, ValidationFailed
from modules.agent import config, files, runs
from modules.agent.engines import REGISTRY
from modules.agent.models import AgentConversation, AgentMessage
from modules.audit import log_action

MAX_TEXT = 100_000
TITLE_LENGTH = 80


async def list_conversations(session: Any, limit: int = 200) -> list[dict[str, Any]]:
    rows = await session.scalars(
        select(AgentConversation).order_by(AgentConversation.updated_at.desc()).limit(limit)
    )
    return [{**c.public(), "running": runs.current(c.id) is not None} for c in rows]


async def create(session: Any, owner_id: str) -> AgentConversation:
    conversation = AgentConversation(owner_id=owner_id, title="", pending=[])
    session.add(conversation)
    await session.commit()
    return conversation


async def get(session: Any, conversation_id: str) -> AgentConversation:
    conversation = await session.get(AgentConversation, conversation_id)
    if conversation is None:
        raise DomainError("agent.no_conversation", "Nie ma takiej rozmowy.", 404)
    return conversation


async def detail(session: Any, conversation_id: str) -> dict[str, Any]:
    conversation = await get(session, conversation_id)
    messages = await session.scalars(
        select(AgentMessage)
        .where(AgentMessage.conversation_id == conversation.id)
        .order_by(AgentMessage.created_at)
    )
    return {
        **conversation.public(),
        "running": runs.current(conversation.id) is not None,
        "pending": conversation.pending or [],
        "messages": [m.public() for m in messages],
    }


async def rename(session: Any, conversation_id: str, title: Any) -> None:
    conversation = await get(session, conversation_id)
    text = str(title or "").strip()
    if not text:
        raise ValidationFailed(["title: podaj nazwę rozmowy"])
    conversation.title = text[:200]
    await session.commit()


async def remove(session: Any, conversation_id: str) -> None:
    conversation = await get(session, conversation_id)
    await runs.stop(conversation.id)
    await session.execute(
        delete(AgentMessage).where(AgentMessage.conversation_id == conversation.id)
    )
    await session.delete(conversation)
    await session.commit()
    await asyncio.to_thread(shutil.rmtree, runs.workdir(conversation_id), True)


async def attach(session: Any, conversation_id: str, name: str, data: bytes) -> dict[str, Any]:
    conversation = await get(session, conversation_id)
    if not data:
        raise ValidationFailed(["plik jest pusty"])
    saved = await asyncio.to_thread(files.save, runs.files_dir(conversation.id), name, data)
    entry = {"name": saved, "size": len(data)}
    conversation.pending = [*(conversation.pending or []), entry]
    await session.commit()
    return entry


async def detach(session: Any, conversation_id: str, name: str) -> None:
    """Usuwa załącznik, który jeszcze nie poszedł z wiadomością."""
    conversation = await get(session, conversation_id)
    left = [a for a in conversation.pending or [] if a["name"] != name]
    if len(left) == len(conversation.pending or []):
        raise DomainError("agent.no_file", "Nie ma takiego niewysłanego załącznika.", 404)
    files.locate(runs.files_dir(conversation.id), name).unlink()
    conversation.pending = left
    await session.commit()


def _choice(cfg: dict[str, Any], body: dict[str, Any]) -> tuple[str, str]:
    model, effort = (str(body.get(k) or "").strip() for k in ("model", "effort"))
    issues = []
    if len(model) > 200 or model.startswith("-"):
        issues.append("model: niepoprawna nazwa modelu")
    efforts = REGISTRY[cfg["engine"]].efforts
    if effort and effort not in efforts:
        issues.append(f"effort: jedno z {', '.join(efforts)} albo puste")
    if issues:
        raise ValidationFailed(issues)
    return model, effort


async def send(
    session: Any, owner_id: str, conversation_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """Zapisuje wiadomość z czekającymi załącznikami i uruchamia odpowiedź agenta w tle."""
    conversation = await get(session, conversation_id)
    content = str(body.get("text") or "").strip()
    attachments = list(conversation.pending or [])
    if not content and not attachments:
        raise ValidationFailed(["text: napisz wiadomość albo dodaj plik"])
    if len(content) > MAX_TEXT:
        raise ValidationFailed(
            [f"text: najwyżej {MAX_TEXT} znaków. Dłuższą treść dołącz jako plik"]
        )
    cfg = await config.load(session)
    if not cfg["engine"]:
        raise DomainError("agent.off", "Agent jest wyłączony. Wybierz silnik w Ustawieniach.", 409)
    choice = _choice(cfg, body) if "model" in body or "effort" in body else None
    run = runs.reserve(conversation.id)
    try:
        if choice is not None:  # bez pól w żądaniu zostaje poprzedni wybór
            conversation.engine = cfg["engine"]
            conversation.model, conversation.effort = choice
        answer = await _store(session, owner_id, conversation, content, attachments)
    except BaseException:
        runs.release(run)
        raise
    runs.launch(run, answer.id)
    return answer.public()


async def _store(
    session: Any,
    owner_id: str,
    conversation: AgentConversation,
    content: str,
    attachments: list[dict[str, Any]],
) -> AgentMessage:
    now = utcnow()
    question = AgentMessage(
        conversation_id=conversation.id,
        role="user",
        text=content,
        attachments=attachments,
        blocks=[],
        created_at=now,
        owner_id=owner_id,
    )
    answer = AgentMessage(
        conversation_id=conversation.id,
        role="assistant",
        status="running",
        attachments=[],
        blocks=[],
        created_at=now + timedelta(milliseconds=1),  # kolejność wiadomości idzie po czasie
        owner_id=owner_id,
    )
    session.add_all([question, answer])
    conversation.pending = []
    conversation.updated_at = now
    if not conversation.title:
        first = content.splitlines()[0] if content else attachments[0]["name"]
        conversation.title = first[:TITLE_LENGTH]
    await session.commit()
    await log_action(session, "agent.message", {"conversation": conversation.id}, owner_id)
    return answer
