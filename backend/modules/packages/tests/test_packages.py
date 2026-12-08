"""Testy paczek: instalacja seedów i przepływy przez dyspozytor."""

from httpx import AsyncClient

KL = {"x-api-key": "klienty-klucz"}


async def install(client: AsyncClient, slug: str) -> None:
    resp = await client.post(f"/api/packages/{slug}/install")
    assert resp.status_code == 200, resp.text


async def test_galeria_seedow(client: AsyncClient) -> None:
    resp = await client.get("/api/packages")
    slugs = [p["slug"] for p in resp.json()]
    assert slugs == [
        "aml",
        "e2e-biuro",
        "e2e-callcenter",
        "e2e-mobile",
        "e2e-sklep",
        "crm",
        "karty",
        "klienty",
        "kyc",
        "sklep-zaplecze",
    ]


async def test_plomba_instalacji_paczki(client: AsyncClient) -> None:
    resp = await client.get("/api/packages")
    assert all(p["installed"] is False for p in resp.json())
    await install(client, "kyc")
    resp = await client.get("/api/packages")
    kyc = next(p for p in resp.json() if p["slug"] == "kyc")
    assert kyc["installed"] is True
    assert kyc["installed_at"]
    resp = await client.get("/api/packages/kyc")
    assert resp.json()["installed"] is True


async def test_klienty_przeplyw(client: AsyncClient) -> None:
    await install(client, "klienty")
    resp = await client.get("/mock/klienty/klienty/customers", headers=KL)
    assert resp.status_code == 200
    assert len(resp.json()["items"]) == 2  # dwa rekordy seeda

    resp = await client.post(
        "/mock/klienty/klienty/customers",
        json={"firstName": "Piotr", "lastName": "Wołos", "pesel": "77030355512"},
        headers=KL,
    )
    assert resp.status_code == 201, resp.text
    created = resp.json()

    resp = await client.patch(f"/mock/klienty/klienty/customers/{created['id']}/block", headers=KL)
    assert resp.status_code == 200 and resp.json()["status"] == "zablokowany"
    resp = await client.patch(f"/mock/klienty/klienty/customers/{created['id']}/block", headers=KL)
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "klienty.juz_zablokowany"

    resp = await client.get("/api/topics/klient-operacje/events")
    assert resp.json()[0]["payload"]["typ"] == "utworzono"


async def test_karty_przeplyw(client: AsyncClient) -> None:
    await install(client, "klienty")
    await install(client, "karty")
    resp = await client.post(
        "/mock/klienty/klienty/customers",
        json={"firstName": "Ewa", "lastName": "Zielińska", "pesel": "66040499988"},
        headers=KL,
    )
    klient = resp.json()

    resp = await client.post(
        "/mock/karty/karty/cards",
        json={"number": "4111111111111111", "limit": 1000, "customerId": klient["id"]},
        headers={"x-api-key": "karty-klucz"},
    )
    assert resp.status_code == 201, resp.text

    # suma limitów ponad 50000 → 409
    resp = await client.post(
        "/mock/karty/karty/cards",
        json={"number": "5500000000000012", "limit": 100000, "customerId": klient["id"]},
        headers={"x-api-key": "karty-klucz"},
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "karty.limit"

    # klient zablokowany → 422
    await client.patch(f"/mock/klienty/klienty/customers/{klient['id']}/block", headers=KL)
    resp = await client.post(
        "/mock/karty/karty/cards",
        json={"number": "5500000000000004", "limit": 100, "customerId": klient["id"]},
        headers={"x-api-key": "karty-klucz"},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "klient.zablokowany"


async def test_komunikat_trafia_do_kolejki(client: AsyncClient) -> None:
    await install(client, "klienty")
    resp = await client.post(
        "/mock/klienty/klienty/customers",
        json={"firstName": "Ada", "lastName": "Kowal", "pesel": "77030311122"},
        headers=KL,
    )
    assert resp.status_code == 201, resp.text
    resp = await client.get("/api/queues/klienty-komunikaty/messages")
    assert resp.status_code == 200, resp.text
    entry = resp.json()[0]
    assert entry["queue"] == "klienty-komunikaty"
    assert entry["payload"]["typ"] == "utworzono"
    # ten sam payload trafił też do logu eventów (Kafka)
    resp = await client.get("/api/topics/klient-operacje/events")
    assert resp.status_code == 200, resp.text
    assert resp.json()[0]["payload"] == entry["payload"]
    # oba kanały należą do systemu z paczki
    resp = await client.get("/api/topics", params={"system": "klienty"})
    assert [t["slug"] for t in resp.json()] == ["klient-operacje"]
    resp = await client.get("/api/queues", params={"system": "klienty"})
    assert [q["slug"] for q in resp.json()] == ["klienty-komunikaty"]


async def test_aml_decyzje(client: AsyncClient) -> None:
    await install(client, "aml")
    resp = await client.post("/mock/aml/aml/checks", json={"pesel": "1111222239", "amount": 10})
    assert resp.json() == {"decision": "rewizja"}
    resp = await client.post("/mock/aml/aml/checks", json={"pesel": "47010112345", "amount": 10})
    assert resp.json()["decision"] == "odmowa"
    resp = await client.post("/mock/aml/aml/checks", json={"amount": 10})
    assert resp.status_code == 400  # brak pesel
    # co piąte żądanie → 429 (trzy wykonane powyżej)
    await client.post("/mock/aml/aml/checks", json={"pesel": "111", "amount": 1})
    resp = await client.post("/mock/aml/aml/checks", json={"pesel": "222", "amount": 1})
    assert resp.status_code == 429


async def test_paczka_oddaje_konfiguracje(client: AsyncClient) -> None:
    """Eksport i ponowny import paczki nic nie gubi: katalog, auth-fault, zachowanie i obiekt."""
    await client.post("/api/systems", json={"name": "Magazyn", "folder": "logistyka"})
    await client.post(
        "/api/objects",
        json={
            "key": "paleta",
            "name": "Paleta",
            "folder": "logistyka",
            "fields": [{"key": "numer", "label": "Numer", "type": "text", "required": True}],
        },
    )
    service = (await client.post("/api/systems/magazyn/services", json={"slug": "wysylki"})).json()
    await client.put(
        f"/api/services/{service['id']}",
        json={
            "auth_fault_enabled": True,
            "auth_fault_status": 403,
            "auth_fault_code": "brak_tokena",
            "auth_fault_message": "Odmowa dostępu",
        },
    )
    await client.post(
        f"/api/services/{service['id']}/endpoints",
        json={
            "method": "post",
            "path": "/paleta",
            "spec": {
                "auth": {"header": "X-Token", "expected": "sekret"},
                "behavior": {
                    "kind": "create",
                    "object": "paleta",
                    "map": {"numer": "{{request.body.numer}}"},
                },
                "success": {"status": 201},
            },
        },
    )
    pkg = (await client.get("/api/packages/magazyn/export")).json()
    assert pkg["system"]["folder"] == "logistyka"
    assert pkg["objects"][0]["key"] == "paleta"
    assert pkg["objects"][0]["folder"] == "logistyka"
    assert pkg["services"][0]["auth_fault_status"] == 403
    assert pkg["services"][0]["auth_fault_message"] == "Odmowa dostępu"

    resp = await client.post("/api/packages/import", json=pkg)
    assert resp.status_code == 200, resp.text
    # mock po imporcie wciąż udaje to samo: dopóki przełącznik włączony, każdy request dostaje stary błąd
    resp = await client.post("/mock/magazyn/wysylki/paleta", json={"numer": "A-1"})
    assert resp.status_code == 403, resp.text
    assert resp.json()["error"]["code"] == "brak_tokena"
    # po wyłączeniu przełącznika endpoint z paczki znów zapisuje rekord w obiekcie z paczki
    service = (await client.get("/api/systems/magazyn/services")).json()[0]
    await client.put(f"/api/services/{service['id']}", json={"auth_fault_enabled": False})
    resp = await client.post(
        "/mock/magazyn/wysylki/paleta", json={"numer": "A-1"}, headers={"X-Token": "sekret"}
    )
    assert resp.status_code == 201, resp.text
    records = (await client.get("/api/objects/paleta/records")).json()
    assert records[0]["data"]["numer"] == "A-1"


async def test_paczka_niesie_konfiguracje_brokerow_w7(client: AsyncClient) -> None:
    """Round-trip W7: temat z partycjami i DLT, exchange topic, kolejka quorum z DLQ i binding."""
    await client.post("/api/systems", json={"name": "Hurt"})
    await client.post(
        "/api/topics",
        json={
            "slug": "hurt-zamowienia",
            "system": "hurt",
            "config": {"partitions": 3, "cleanup_policy": "compact", "dead_letter": True},
        },
    )
    await client.post("/api/exchanges", json={"name": "hurt-ex", "type": "topic", "system": "hurt"})
    await client.post(
        "/api/queues",
        json={
            "slug": "hurt-pl",
            "system": "hurt",
            "queue_type": "quorum",
            "arguments": {"x-delivery-limit": 3, "x-message-ttl": 60000},
        },
    )
    await client.post(
        "/api/exchanges/hurt-ex/bindings", json={"queue": "hurt-pl", "routing_key": "*.pl"}
    )
    await client.post("/api/queues/hurt-pl/dlq")
    pkg = (await client.get("/api/packages/hurt/export")).json()
    assert [t["slug"] for t in pkg["topics"]] == ["hurt-zamowienia"]  # DLT z konfiguracji
    assert {e["name"]: e["type"] for e in pkg["exchanges"]} == {
        "hurt-ex": "topic",
        "hurt-pl.dlx": "direct",
    }
    # czyste środowisko: usuwamy kanały i importujemy paczkę od nowa
    await client.delete("/api/topics/hurt-zamowienia")
    for q in ("hurt-pl", "hurt-pl.dlq"):
        await client.delete(f"/api/queues/{q}")
    for ex in ("hurt-ex", "hurt-pl.dlx"):
        await client.delete(f"/api/exchanges/{ex}")
    resp = await client.post("/api/packages/import", json=pkg)
    assert resp.status_code == 200, resp.text
    again = (await client.get("/api/packages/hurt/export")).json()
    for part in ("topics", "exchanges", "queues", "bindings"):
        assert again[part] == pkg[part], part
    topics = [t["slug"] for t in (await client.get("/api/topics?system=hurt")).json()]
    assert topics == ["hurt-zamowienia", "hurt-zamowienia.DLT"]
    resp = await client.post(
        "/api/exchanges/hurt-ex/publish", json={"routing_key": "nowe.pl", "payload": {}}
    )
    assert resp.json()["routed"] == ["hurt-pl"]


async def test_mcp_enabled_przechodzi_przez_eksport_i_import(client: AsyncClient) -> None:
    await install(client, "klienty")
    assert (await client.get("/api/systems/klienty")).json()["mcp_enabled"] is False
    await client.put(
        "/api/systems/klienty",
        json={"mcp_enabled": True, "mcp_excluded": ["service:klienty"]},
    )
    exported = (await client.get("/api/packages/klienty/export")).json()
    assert exported["system"]["mcp_enabled"] is True
    await install(client, "klienty")  # seed bez pola: wyłączone
    assert (await client.get("/api/systems/klienty")).json()["mcp_enabled"] is False
    resp = await client.post("/api/packages/import", json=exported)
    assert resp.status_code == 200, resp.text
    assert (await client.get("/api/systems/klienty")).json()["mcp_enabled"] is True
    assert (await client.get("/api/systems/klienty")).json()["mcp_excluded"] == ["service:klienty"]
