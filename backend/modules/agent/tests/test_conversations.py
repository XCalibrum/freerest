"""Ustawienia, rozmowy i odpowiedzi z podstawionym silnikiem (prawdziwy proces, sztuczna treść)."""

import asyncio
import json
import sys

import pytest

from modules.agent import runs
from modules.agent.engines import REGISTRY, Event, Status
from modules.agent.engines.process import Command

SAY = """
import json, sys, time
def out(kind, **data):
    print(json.dumps({"kind": kind, "data": data}), flush=True)
prompt = sys.stdin.read()
"""


class FakeEngine:
    """Silnik ze skryptu Pythona. Zapamiętuje zadania."""

    efforts = ("low", "high")

    def __init__(self, *scripts: str) -> None:
        self.scripts = list(scripts)
        self.jobs = []

    async def status(self, _):
        return Status(True, "1.0")

    def command(self, job):
        self.jobs.append(job)
        job.secret_file.write_text(job.mcp_token, encoding="utf-8")
        script = self.scripts.pop(0) if len(self.scripts) > 1 else self.scripts[0]
        return Command([sys.executable, "-c", SAY + script], job.prompt)

    def parse(self, line):
        data = json.loads(line)
        return [Event(data["kind"], data["data"])]


@pytest.fixture
async def talk(client, monkeypatch):
    """Rozmowa z włączonym silnikiem: `await talk(skrypt, ...)` → (silnik, id rozmowy)."""

    async def make(*scripts: str):
        engine = FakeEngine(*scripts)
        monkeypatch.setitem(REGISTRY, "claude-cli", engine)
        assert (
            await client.put("/api/agent/settings", json={"engine": "claude-cli"})
        ).status_code == 200
        return engine, (await client.post("/api/agent/conversations")).json()["id"]

    return make


async def _ask(client, cid: str, text: str) -> dict:
    sent = await client.post(f"/api/agent/conversations/{cid}/messages", json={"text": text})
    assert sent.status_code == 202, sent.text
    return sent.json()


async def _settle(client, cid: str) -> dict:
    run = runs.current(cid)
    if run is not None:
        await asyncio.wait_for(run.task, 20)
    return (await client.get(f"/api/agent/conversations/{cid}")).json()


async def test_settings_hide_key_and_drop_it_on_new_address(client) -> None:
    put = await client.put(
        "/api/agent/settings",
        json={"api_base_url": "http://a.test/v1", "api_model": "m", "api_key": "tajny"},
    )
    assert put.json()["has_api_key"] is True
    assert "tajny" not in put.text
    same = await client.put("/api/agent/settings", json={"api_base_url": "http://a.test/v2"})
    assert same.json()["has_api_key"] is True
    moved = await client.put("/api/agent/settings", json={"api_base_url": "http://b.test/v1"})
    assert moved.json()["has_api_key"] is False
    bad = await client.put("/api/agent/settings", json={"engine": "inny", "timeout_minutes": 0})
    assert bad.status_code == 422 or bad.status_code == 400
    assert len(bad.json()["error"]["issues"]) == 2


async def test_off_by_default(client) -> None:
    cid = (await client.post("/api/agent/conversations")).json()["id"]
    assert (await client.get("/api/agent/status")).json()["engine"] == ""
    sent = await client.post(f"/api/agent/conversations/{cid}/messages", json={"text": "hej"})
    assert sent.status_code == 409
    assert sent.json()["error"]["code"] == "agent.off"


async def test_foreign_page_cannot_start_agent(client) -> None:
    got = await client.post("/api/agent/conversations", headers={"Sec-Fetch-Site": "cross-site"})
    assert got.status_code == 403


async def test_answer_with_tools_and_secret_hidden(client, talk, agent_dir) -> None:
    engine, cid = await talk(
        """
out("delta", text="Ro")
out("text", text="Robię")
out("tool", id="1", name="create_credential", input={"name": "x", "secret": "haslo123"})
out("tool_result", id="1", ok=True, text="{}")
out("text", text="Gotowe")
out("result", error=False, text="Gotowe")
"""
    )
    await _ask(client, cid, "Zrób system\nszczegóły")
    got = await _settle(client, cid)
    assert got["title"] == "Zrób system"
    answer = got["messages"][1]
    assert (answer["status"], answer["text"]) == ("done", "Gotowe")
    assert [b["type"] for b in answer["blocks"]] == ["text", "tool", "text"]
    assert answer["blocks"][1]["ok"] is True
    assert "haslo123" not in json.dumps(got)
    assert list((agent_dir / "sekrety").iterdir()) == []
    assert engine.jobs[0].resume is False


async def test_session_continues_and_recovers(client, talk) -> None:
    ok = 'out("text", text="ok"); out("result", error=False, text="ok")'
    engine, cid = await talk(ok, ok, "sys.exit(1)", ok)
    for text in ("pierwsza", "druga", "trzecia"):
        await _ask(client, cid, text)
        assert (await _settle(client, cid))["messages"][-1]["status"] == "done"
    first, second, lost, fresh = engine.jobs
    assert second.resume and second.session_id == first.session_id
    assert "<historia>" not in second.prompt
    assert lost.resume and not fresh.resume
    assert "pierwsza" in fresh.prompt
    assert fresh.session_id != first.session_id


async def test_model_and_effort_chosen_per_conversation(client, talk) -> None:
    engine, cid = await talk('out("text", text="ok"); out("result", error=False, text="ok")')
    await client.put("/api/agent/settings", json={"claude_model": "haiku", "effort": "low"})
    url = f"/api/agent/conversations/{cid}/messages"
    for body in ({}, {"model": "opus", "effort": "high"}, {}, {"model": "", "effort": ""}):
        assert (await client.post(url, json={"text": "x", **body})).status_code == 202
        await _settle(client, cid)
    used = [(j.model, j.effort) for j in engine.jobs]
    assert used == [("haiku", "low"), ("opus", "high"), ("opus", "high"), ("haiku", "low")]
    assert engine.jobs[-1].resume  # zmiana modelu nie gubi sesji CLI
    bad = await client.post(url, json={"text": "x", "model": "--zle", "effort": "max"})
    assert len(bad.json()["error"]["issues"]) == 2
    other = await client.put("/api/agent/settings", json={"engine": "openhands"})
    assert other.json()["effort"] == ""


async def test_stop_keeps_what_was_said(client, talk) -> None:
    _, cid = await talk('out("delta", text="Zaczynam"); time.sleep(60)')
    await _ask(client, cid, "długo")
    busy = await client.post(f"/api/agent/conversations/{cid}/messages", json={"text": "i"})
    assert busy.json()["error"]["code"] == "agent.busy"
    for _ in range(100):
        if runs.current(cid).partial:
            break
        await asyncio.sleep(0.05)
    got = (await client.post(f"/api/agent/conversations/{cid}/stop")).json()
    assert got["running"] is False
    assert got["messages"][-1]["status"] == "cancelled"
    assert got["messages"][-1]["text"] == "Zaczynam"


async def test_failure_shows_reason(client, talk) -> None:
    _, cid = await talk('out("result", error=True, text="Limit konta"); sys.exit(1)')
    await _ask(client, cid, "hej")
    answer = (await _settle(client, cid))["messages"][-1]
    assert (answer["status"], answer["error"]) == ("failed", "Limit konta")


async def test_stream_sends_snapshot_and_done(client, talk) -> None:
    _, cid = await talk(
        'time.sleep(0.5); out("text", text="A"); out("result", error=False, text="A")'
    )
    await _ask(client, cid, "hej")
    body = (await client.get(f"/api/agent/conversations/{cid}/stream")).text
    kinds = [line[7:] for line in body.splitlines() if line.startswith("event: ")]
    assert kinds == ["snapshot", "block", "done"]


async def test_attachments(client, talk, agent_dir) -> None:
    engine, cid = await talk('out("text", text="ok"); out("result", error=False, text="ok")')
    url = f"/api/agent/conversations/{cid}/attachments"
    for name in ("../a.csv", "a.csv", "b.txt"):
        assert (await client.post(url, params={"name": name}, content=b"x")).status_code == 201
    assert (await client.delete(f"{url}/b.txt")).status_code == 204
    files = agent_dir / "rozmowy" / cid / "pliki"
    assert sorted(p.name for p in files.iterdir()) == ["a-2.csv", "a.csv"]
    await _ask(client, cid, "")
    got = await _settle(client, cid)
    assert got["pending"] == []
    assert [a["name"] for a in got["messages"][0]["attachments"]] == ["a.csv", "a-2.csv"]
    assert "a-2.csv" in engine.jobs[0].prompt
    assert (await client.delete(f"{url}/a.csv")).status_code == 404  # już wysłany
    assert (await client.delete(f"/api/agent/conversations/{cid}")).status_code == 204
    assert not files.exists()


async def test_restart_closes_hanging_answers(client, talk, monkeypatch) -> None:
    _, cid = await talk('out("text", text="ok"); out("result", error=False, text="ok")')
    monkeypatch.setattr(runs, "launch", lambda run, _: runs.release(run))
    await _ask(client, cid, "hej")
    await runs.recover()
    answer = (await client.get(f"/api/agent/conversations/{cid}")).json()["messages"][-1]
    assert answer["status"] == "failed"
