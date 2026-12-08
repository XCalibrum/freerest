"""Wiele systemów docelowych: wspólny adres i poświadczenie per system, stary zapis jako jeden system."""

from httpx import AsyncClient

from modules.connectors.spec import target_config
from modules.connectors.targets import join_url, system_of, upgrade_target
from modules.connectors.tests.helpers import connector


def test_adres_uslugi_wzgledem_systemu() -> None:
    assert join_url("http://a.local/", "") == "http://a.local"
    assert join_url("http://a.local", "/api/v2/") == "http://a.local/api/v2"
    assert join_url("http://a.local", "https://b.local/x") == "https://b.local/x"


def test_stary_zapis_staje_sie_jednym_systemem() -> None:
    old = {
        "credential_id": "k1",
        "services": [
            {"id": "a", "kind": "rest", "base_url": "http://c.local"},
            {"id": "b", "kind": "rest", "base_url": "http://c.local"},
        ],
    }
    new = upgrade_target(old)
    [system] = new["systems"]
    assert system["base_url"] == "http://c.local" and system["credential_id"] == "k1"
    assert {s["system"] for s in new["services"]} == {system["id"]}
    assert [s["base_url"] for s in new["services"]] == ["", ""]
    assert upgrade_target(new) == new


async def test_dwa_systemy_z_wlasnym_adresem(client: AsyncClient) -> None:
    body = connector()
    erp, ksiegi = (
        body["target"]["services"][0],
        {
            "id": "k",
            "system": "s2",
            "slug": "sklep",
            "kind": "rest",
            "operations": [{"id": "tg2", "method": "GET", "path": "/faktury"}],
        },
    )
    erp |= {"system": "s1", "base_url": "/api"}
    body["target"] = {
        "systems": [
            {"id": "s1", "name": "ERP", "base_url": "http://erp.local"},
            {"id": "s2", "name": "Księgowość", "base_url": "http://ksiegi.local"},
        ],
        "services": [erp, ksiegi],
    }
    resp = await client.post("/api/connectors", json=body)
    assert resp.status_code == 201, resp.text
    target = resp.json()["target"]
    urls = [
        target_config(s, s["operations"][0], system_of(target, s))["base_url"]
        for s in target["services"]
    ]
    assert urls == ["http://erp.local/api", "http://ksiegi.local"]


async def test_usluga_bez_adresu_wymaga_adresu_systemu(client: AsyncClient) -> None:
    body = connector(target={"base_url": ""})
    resp = await client.post("/api/connectors", json=body)
    assert resp.status_code == 400
    assert any(i.startswith("target.services[0].base_url") for i in resp.json()["error"]["issues"])
