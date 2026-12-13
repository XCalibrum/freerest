"""Silniki: argumenty poleceń, odczyt strumienia i proces roboczy OpenHands."""

import importlib.util
import io
import json
from types import SimpleNamespace as Ns

import httpx
import pytest

from app.core import outbound
from app.core.config import get_settings
from modules.agent.engines import Job
from modules.agent.engines.claude_cli import ClaudeCli
from modules.agent.engines.openhands import WORKER, OpenHands
from modules.agent.engines.process import child_env


@pytest.fixture
def job(tmp_path, monkeypatch):
    program = tmp_path / "program.exe"
    program.touch()
    monkeypatch.setattr(get_settings(), "agent_claude_path", str(program))
    monkeypatch.setattr(get_settings(), "agent_openhands_python", str(program))
    return Job(
        prompt="zrób",
        system_prompt="zasady",
        session_id="00000000-0000-0000-0000-000000000001",
        resume=False,
        model="m",
        workdir=tmp_path,
        secret_file=tmp_path / "s.json",
        state_dir=tmp_path / "stan",
        mcp_url="http://127.0.0.1:8300/mcp/agent",
        mcp_token="TOKEN",
        effort="high",
        api_base_url="http://model.test/v1",
        api_key="KLUCZ",
    )


def test_claude_has_only_our_tools_and_no_secret_in_argv(job) -> None:
    command = ClaudeCli().command(job)
    argv = command.argv
    assert argv[argv.index("--tools") + 1] == "Read"
    assert {"--strict-mcp-config", "--restricted", "--session-id"} <= set(argv)
    assert argv[argv.index("--effort") + 1] == "high"
    assert "TOKEN" not in " ".join(argv)
    assert "TOKEN" in job.secret_file.read_text(encoding="utf-8")
    assert command.stdin == "zrób"


def test_claude_stream() -> None:
    parse = ClaudeCli().parse
    tool = {"type": "tool_use", "id": "1", "name": "mcp__freerest__list_systems", "input": {}}
    line = json.dumps({"type": "assistant", "message": {"content": [tool]}})
    assert parse(line)[0].data["name"] == "list_systems"
    read = {
        "type": "tool_use",
        "id": "2",
        "name": "Read",
        "input": {"file_path": "C:\\x\\pliki\\a.png"},
    }
    line = json.dumps({"type": "assistant", "message": {"content": [read]}})
    assert parse(line)[0].data["input"] == {"file": "a.png"}
    delta = {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "a"}}
    assert parse(json.dumps({"type": "stream_event", "event": delta}))[0].kind == "delta"
    result = [{"type": "text", "text": "źle"}]
    back = {"type": "tool_result", "tool_use_id": "1", "is_error": True, "content": result}
    event = parse(json.dumps({"type": "user", "message": {"content": [back]}}))[0]
    assert event.data == {"id": "1", "ok": False, "text": "źle"}
    assert parse("nie json") == []


def test_openhands_secrets_only_in_file(job) -> None:
    command = OpenHands().command(job)
    assert "KLUCZ" not in " ".join(command.argv)
    assert json.loads(job.secret_file.read_text(encoding="utf-8"))["api_key"] == "KLUCZ"
    assert OpenHands().parse('{"kind": "obce"}') == []


def test_engine_does_not_see_freerest_env(monkeypatch) -> None:
    monkeypatch.setenv("FREEREST_SECRET_KEY", "x")
    assert "FREEREST_SECRET_KEY" not in child_env({})


def _worker():
    spec = importlib.util.spec_from_file_location("openhands_worker_test", WORKER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_worker_translates_sdk_events() -> None:
    worker = _worker()
    stream = io.StringIO()
    out = worker.Output(stream)

    def event(name, **fields):
        return type(name, (), fields)()

    call = Ns(arguments='{"name": "X"}')
    out.on_event(
        event(
            "ActionEvent",
            tool_name="create_system",
            tool_call_id="1",
            tool_call=call,
            thought=[Ns(text="Tworzę")],
        )
    )
    seen = Ns(text="{}", is_error=False)
    out.on_event(
        event("ObservationEvent", tool_name="create_system", tool_call_id="1", observation=seen)
    )
    out.on_event(event("ActionEvent", tool_name="finish", action=Ns(message="Gotowe")))
    lines = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert [x["kind"] for x in lines] == ["text", "tool", "tool_result", "text"]
    assert lines[1]["data"]["input"] == {"name": "X"}
    assert "klucz" in worker.explain("AuthenticationError")
    assert "MaxIter" not in worker.explain("MaxIterationsReached")


def test_worker_finds_lost_http_status() -> None:
    worker = _worker()
    inner = type("APIStatusError", (Exception,), {"status_code": 401})()
    outer = type("LLMBadRequestError", (Exception,), {"status_code": 400})()
    outer.__cause__ = inner
    assert worker.cause_name(outer) == "Authentication"
    assert "BadRequest" in worker.cause_name(type("LLMBadRequestError", (Exception,), {})())


async def test_openhands_model_list(client, monkeypatch) -> None:
    def server(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer k"
        assert request.url.path == "/v1/models"
        return httpx.Response(200, json={"data": [{"id": "b"}, {"id": "a"}]})

    monkeypatch.setattr(outbound, "transport", httpx.MockTransport(server))
    cfg = {"engine": "openhands", "api_base_url": "http://m.test/v1", "api_key": "k"}
    await client.put("/api/agent/settings", json=cfg)
    got = (await client.get("/api/agent/models")).json()
    assert (got["models"], got["problem"]) == (["a", "b"], "")
    assert "none" in got["efforts"]
    down = httpx.MockTransport(lambda _: httpx.Response(404, text="brak"))
    monkeypatch.setattr(outbound, "transport", down)
    got = (await client.get("/api/agent/models")).json()
    assert (got["models"], got["problem"]) == ([], "Serwer nie podaje listy modeli.")
