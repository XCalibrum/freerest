"""W2: deklaracja obiektu wystawia komplet usług; zmiana i usunięcie je aktualizuje."""

import re

from httpx import AsyncClient

ENV = (
    '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
    "<soap:Body><{op}>{inner}</{op}></soap:Body></soap:Envelope>"
)


def _env(op: str, **fields: str) -> str:
    return ENV.format(op=op, inner="".join(f"<{k}>{v}</{k}>" for k, v in fields.items()))


async def _crm_klient(client: AsyncClient) -> dict:
    await client.post("/api/systems", json={"name": "CRM"})
    resp = await client.post(
        "/api/objects",
        json={
            "key": "klient",
            "name": "Klient",
            "systems": ["crm"],
            "fields": [{"key": "imie", "required": True}, {"key": "pesel", "unique": True}],
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_deklaracja_obiektu_od_razu_wystawia_uslugi(client: AsyncClient) -> None:
    obj = await _crm_klient(client)
    assert obj["systems"] == ["crm"]
    exp = (await client.get("/api/objects/klient/exposure?system=crm")).json()
    assert exp["rest"]["base_url"] == "/mock/crm/klient-rest"
    assert len(exp["rest"]["endpoints"]) == 5
    assert {o["name"] for o in exp["soap"]["operations"]} == {
        f"{op}_klient" for op in ("list", "create", "get", "update", "delete")
    }
    assert exp["topic"]["slug"] == "klient-crm-topic"
    assert exp["queue"]["slug"] == "klient-crm-queue"


async def test_obiekt_z_nieznanym_systemem_nie_zostaje(client: AsyncClient) -> None:
    resp = await client.post("/api/objects", json={"key": "x", "systems": ["brak"]})
    assert resp.status_code == 404, resp.text
    assert (await client.get("/api/objects")).json() == []


async def test_pelny_cykl_rest_crud(client: AsyncClient) -> None:
    await _crm_klient(client)
    base = "/mock/crm/klient-rest/klient"
    resp = await client.post(base, json={"imie": "Ala", "pesel": "1"})
    assert resp.status_code == 201, resp.text
    rid = resp.json()["id"]
    assert (await client.get(base)).status_code == 200
    assert (await client.get(f"{base}/{rid}")).json()["imie"] == "Ala"
    resp = await client.put(f"{base}/{rid}", json={"imie": "Ola"})
    assert resp.status_code == 200 and resp.json()["imie"] == "Ola"
    assert (await client.delete(f"{base}/{rid}")).status_code == 200
    assert (await client.get(f"{base}/{rid}")).status_code == 404
    events = (await client.get("/api/topics/klient-crm-topic/events")).json()
    assert {e["payload"]["event"] for e in events} == {
        "klient.created",
        "klient.updated",
        "klient.deleted",
    }
    queues = (await client.get("/api/queues")).json()
    q = next(q for q in queues if q["slug"] == "klient-crm-queue")
    msgs = (await client.get(f"/api/queues/{q['slug']}/messages")).json()
    assert len(msgs) == 3


async def test_pelny_cykl_soap_crud(client: AsyncClient) -> None:
    await _crm_klient(client)
    url = "/soap/crm/klient-soap"
    resp = await client.post(url, content=_env("create_klient", imie="Ala", pesel="7"))
    assert resp.status_code == 201, resp.text
    assert "soap:Envelope" in resp.text, resp.text
    rid = re.search(r"<ns:id>([^<]+)</ns:id>", resp.text).group(1)  # type: ignore[union-attr]
    assert "Ala" in (await client.post(url, content=_env("list_klient"))).text
    assert "Ala" in (await client.post(url, content=_env("get_klient", id=rid))).text
    resp = await client.post(url, content=_env("update_klient", id=rid, imie="Ola"))
    assert "Ola" in resp.text
    assert (await client.post(url, content=_env("delete_klient", id=rid))).status_code == 200
    resp = await client.post(url, content=_env("get_klient", id=rid))
    assert "Fault" in resp.text


async def test_wygenerowane_zasoby_tylko_do_podgladu(client: AsyncClient) -> None:
    await _crm_klient(client)
    exp = (await client.get("/api/objects/klient/exposure?system=crm")).json()
    sid = exp["rest"]["service_id"]
    ep = exp["rest"]["endpoints"][0]["id"]
    for resp, code in (
        (await client.put(f"/api/services/{sid}", json={"description": "x"}), "systems.readonly"),
        (await client.delete(f"/api/services/{sid}"), "systems.readonly"),
        (
            await client.post(f"/api/services/{sid}/endpoints", json={"path": "/x"}),
            "systems.readonly",
        ),
        (await client.delete(f"/api/endpoints/{ep}"), "systems.readonly"),
        (await client.put("/api/topics/klient-crm-topic", json={"name": "x"}), "events.readonly"),
        (
            await client.delete(f"/api/queues/{exp['queue']['id']}"),
            "queues.readonly",
        ),
    ):
        assert resp.status_code == 403, resp.text
        assert resp.json()["error"]["code"] == code


async def test_zmiana_systemow_i_usuniecie_obiektu(client: AsyncClient) -> None:
    obj = await _crm_klient(client)
    await client.post("/api/systems", json={"name": "ERP"})
    resp = await client.put(f"/api/objects/{obj['id']}", json={"systems": ["erp"]})
    assert resp.json()["systems"] == ["erp"]
    assert (await client.get("/mock/crm/klient-rest/klient")).status_code == 404
    assert (await client.get("/mock/erp/klient-rest/klient")).status_code == 200
    assert (await client.delete(f"/api/objects/{obj['id']}")).status_code in (200, 204)
    assert (await client.get("/mock/erp/klient-rest/klient")).status_code == 404
    assert (await client.get("/api/topics")).json() == []
    assert (await client.get("/api/queues")).json() == []


async def test_dlq_i_dlt_domyslnie_z_mozliwoscia_wylaczenia(client: AsyncClient) -> None:
    await _crm_klient(client)
    exp = (await client.get("/api/objects/klient/exposure?system=crm")).json()
    assert exp["topic"]["config"]["dead_letter"] is True
    assert exp["queue"]["arguments"]["x-dead-letter-exchange"] == "klient-crm-queue.dlx"
    await client.post("/api/systems", json={"name": "ERP"})
    resp = await client.post(
        "/api/systems/erp/objects", json={"key": "klient", "dead_letter": False}
    )
    assert resp.status_code == 200, resp.text
    exp = (await client.get("/api/objects/klient/exposure?system=erp")).json()
    assert exp["topic"]["config"]["dead_letter"] is False
    assert "x-dead-letter-exchange" not in exp["queue"]["arguments"]
    # konfiguracja brokera wygenerowanej kolejki jest edytowalna (włączenie DLQ później)
    resp = await client.post(f"/api/queues/{exp['queue']['slug']}/dlq")
    assert resp.status_code == 200
