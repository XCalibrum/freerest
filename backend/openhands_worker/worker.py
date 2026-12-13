"""Proces roboczy silnika OpenHands: jedna odpowiedź agenta.

Uruchamia go freerest Pythonem z `backend/.venv-openhands`: `python worker.py <zadanie.json>`, prompt na stdin.
Nie importuje nic z `app` ani `modules`. Wyjście: linie JSON `{"kind", "data"}`:
`thinking`, `delta`, `text`, `tool`, `tool_result`, a na końcu `result`. Dziennik SDK idzie na stderr.
Agent nie ma powłoki ani plików, jego jedyne narzędzia to serwer MCP freeresta."""

import base64
import json
import mimetypes
import os
import sys
import traceback
import uuid
from pathlib import Path
from typing import Any

INTERNAL_TOOLS = {"finish", "think"}

# przyczyna po nazwie wyjątku albo kodzie SDK → co zrobić (bez treści wyjątku: bywa w niej klucz i adres)
_REASONS = (
    (
        "MaxIterations",
        "Agent wykonał dozwoloną liczbę kroków i przerwał. Napisz „kontynuuj” albo podziel zadanie.",
    ),
    ("Authentication", "Serwer modelu odrzucił klucz API. Sprawdź klucz w Ustawieniach."),
    ("PermissionDenied", "Klucz API nie ma dostępu do tego modelu."),
    (
        "NotFound",
        "Serwer nie zna tego modelu albo adresu. Sprawdź adres API i nazwę modelu w Ustawieniach.",
    ),
    ("RateLimit", "Serwer modelu ogranicza liczbę zapytań albo skończył się limit konta."),
    ("ContextWindow", "Rozmowa jest za długa dla tego modelu. Zacznij nową."),
    ("MCP", "Agent nie połączył się z narzędziami freeresta."),
    ("Timeout", "Serwer modelu nie odpowiedział na czas."),
    ("Connection", "Brak połączenia z serwerem modelu. Sprawdź adres API w Ustawieniach."),
    (
        "BadRequest",
        "Serwer modelu odrzucił zapytanie. Model musi obsługiwać wywoływanie narzędzi i wybrany poziom myślenia.",
    ),
)


def known(name: str) -> str | None:
    return next((text for part, text in _REASONS if part.lower() in name.lower()), None)


def explain(name: str) -> str:
    return known(name) or f"Silnik OpenHands zakończył się błędem ({name})."


_BY_STATUS = {401: "Authentication", 403: "PermissionDenied", 404: "NotFound", 429: "RateLimit"}


def cause_name(exc: BaseException) -> str:
    """Nazwa właściwej przyczyny. SDK opakowuje wyjątki i potrafi zgubić status, np. 401 → BadRequest."""
    chain: list[BaseException] = []
    current: BaseException | None = exc
    while current is not None and current not in chain:
        chain.append(current)
        current = (
            getattr(current, "original_exception", None) or current.__cause__ or current.__context__
        )
    for item in chain:
        status = getattr(item, "status_code", None)
        response = getattr(getattr(item, "response", None), "status_code", None)
        if found := _BY_STATUS.get(status) or _BY_STATUS.get(response):
            return found
    # wbudowane wyjątki (np. FileNotFoundError) nie mówią nic o serwerze modelu
    names = [type(x).__name__ for x in chain if type(x).__module__ != "builtins"]
    return next((n for n in names if known(n)), type(exc).__name__)


def text_of(blocks: Any) -> str:
    return "\n".join(t for b in blocks or [] if isinstance(t := getattr(b, "text", None), str))


class Output:
    """Zdarzenia SDK rozpoznawane po nazwie klasy → linie dla freeresta."""

    def __init__(self, stream: Any) -> None:
        self.stream = stream
        self.last_text = ""
        self.error = ""
        self.thinking = False

    def emit(self, kind: str, **data: Any) -> None:
        self.thinking = kind == "thinking"
        self.stream.write(
            json.dumps({"kind": kind, "data": data}, ensure_ascii=False, default=str) + "\n"
        )
        self.stream.flush()

    def say(self, text: str) -> None:
        if text.strip() and text != self.last_text:
            self.last_text = text
            self.emit("text", text=text)

    def on_token(self, chunk: Any) -> None:
        for choice in getattr(chunk, "choices", None) or []:
            delta = getattr(choice, "delta", None)
            if getattr(delta, "reasoning_content", None) and not self.thinking:
                self.emit("thinking")
            text = getattr(delta, "content", None)
            if isinstance(text, str) and text:
                self.emit("delta", text=text)

    def on_event(self, event: Any) -> None:
        kind = type(event).__name__
        if kind == "MessageEvent":
            if getattr(event, "source", "") == "agent":
                self.say(text_of(event.llm_message.content))
        elif kind == "ActionEvent":
            self._action(event)
        elif kind in ("ObservationEvent", "AgentErrorEvent"):
            if event.tool_name in INTERNAL_TOOLS:
                return
            if kind == "AgentErrorEvent":
                text, ok = str(event.error), False
            else:
                seen = event.observation
                text = str(getattr(seen, "text", "") or text_of(getattr(seen, "content", None)))
                ok = not getattr(seen, "is_error", False)
            text = text.removeprefix(f"[Tool '{event.tool_name}' executed.]").strip()
            self.emit("tool_result", id=str(event.tool_call_id), ok=ok, text=text)
        elif kind == "ConversationErrorEvent":
            self.error = explain(str(event.code))

    def _action(self, event: Any) -> None:
        if event.tool_name == "finish":
            self.say(str(getattr(event.action, "message", "") or ""))
            return
        if event.tool_name in INTERNAL_TOOLS:
            return
        self.say(text_of(event.thought))
        try:
            args = json.loads(event.tool_call.arguments or "{}")
        except ValueError:
            args = {}
        self.emit("tool", id=str(event.tool_call_id), name=event.tool_name, input=args)


def image_url(path: str) -> str:
    kind = mimetypes.guess_type(path)[0] or "image/png"
    return f"data:{kind};base64,{base64.b64encode(Path(path).read_bytes()).decode()}"


def answer(job: dict[str, Any], prompt: str, out: Output) -> bool:
    from openhands.sdk import (
        LLM,
        Agent,
        AgentContext,
        Conversation,
        ImageContent,
        Message,
        TextContent,
    )

    conversation = None
    try:
        llm = LLM(
            model=f"openai/{job['model']}",
            base_url=job["base_url"],
            api_key=job.get("api_key") or "none",
            stream=True,
            usage_id="agent",
            num_retries=2,
            retry_min_wait=2,
            retry_max_wait=15,
            timeout=300,
            reasoning_effort=job.get("effort") or None,
        )
        if llm.reasoning_effort and not llm._model_features().supports_reasoning_effort:
            # SDK pomija poziom przy modelach, których nie zna. Wybór użytkownika ma dotrzeć do serwera.
            llm = llm.model_copy(
                update={"litellm_extra_body": {"reasoning_effort": llm.reasoning_effort}}
            )
        agent = Agent(
            llm=llm,
            tools=[],
            system_prompt=job["system_prompt"],
            mcp_config={
                "freerest": {
                    "url": job["mcp_url"],
                    "headers": {"Authorization": f"Bearer {job['mcp_token']}"},
                }
            },
            agent_context=AgentContext(
                load_user_skills=False, load_public_skills=False, load_project_skills=False
            ),
        )
        conversation = Conversation(
            agent=agent,
            workspace=job["workdir"],
            persistence_dir=job["state_dir"],
            conversation_id=uuid.UUID(job["session_id"]),
            callbacks=[out.on_event],
            token_callbacks=[out.on_token],
            max_iteration_per_run=int(job["max_steps"]),
            visualizer=None,
            delete_on_close=False,
        )
        content: list[Any] = [TextContent(text=prompt)]
        if job.get("images"):
            content.append(ImageContent(image_urls=[image_url(p) for p in job["images"]]))
        conversation.send_message(Message(role="user", content=content))
        conversation.run()
        error = out.error
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        cause = cause_name(exc)
        error = known(cause) or out.error or explain(cause)
    out.emit("result", error=bool(error), text=error or out.last_text)
    if conversation is not None:
        try:
            conversation.close()
        except Exception:  # wynik już wysłany
            traceback.print_exc(file=sys.stderr)
    return not error


def main(argv: list[str]) -> int:
    # zdarzenia na prawdziwy stdout, a wszystko, co SDK wypisuje samo, na stderr
    stream = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    job = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    prompt = sys.stdin.buffer.read().decode("utf-8", "replace")
    return 0 if answer(job, prompt, Output(stream)) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
