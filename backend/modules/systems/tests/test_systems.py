"""Testy systemów: odczyt po kluczu i agregacja „jak się dostać”."""

from httpx import AsyncClient


async def test_system_po_kluczu(client: AsyncClient) -> None:
    resp = await client.post("/api/systems", json={"name": "Kamienica"})
    assert resp.status_code == 200, resp.text
    created = resp.json()
    resp = await client.get("/api/systems/kamienica")
    assert resp.status_code == 200, resp.text
    assert resp.json()["id"] == created["id"]
    resp = await client.get("/api/systems/brak")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "systems.not_found"


async def test_dostep_do_systemu(client: AsyncClient) -> None:
    await client.post("/api/systems", json={"name": "Kamienica"})
    resp = await client.post(
        "/api/systems/kamienica/services",
        json={"slug": "domofon", "type": "rest", "description": "Rozmowa"},
    )
    service = resp.json()
    await client.post("/api/topics", json={"slug": "windy", "system": "kamienica"})
    await client.post("/api/queues", json={"slug": "domofon-log", "system": "kamienica"})
    await client.post(
        f"/api/services/{service['id']}/endpoints",
        json={
            "method": "POST",
            "path": "/call",
            "spec": {
                "auth": {"header": "x-key", "expected": "klucz-1"},
                "publish": {"topic": "windy", "queue": "domofon-log"},
            },
        },
    )
    soap = (
        await client.post("/api/systems/kamienica/services", json={"slug": "brama", "type": "soap"})
    ).json()
    await client.post(
        f"/api/services/{soap['id']}/endpoints", json={"method": "POST", "path": "otworz"}
    )
    resp = await client.get("/api/systems/kamienica/access")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    domofon = next(s for s in data["services"] if s["slug"] == "domofon")
    assert domofon["base_url"] == "/mock/kamienica/domofon"
    assert domofon["endpoints"][0]["url"] == "/mock/kamienica/domofon/call"
    assert domofon["endpoints"][0]["auth_header"] == "x-key"
    assert domofon["endpoints"][0]["auth_expected"] == "klucz-1"
    assert domofon["endpoints"][0]["publish_topic"] == "windy"
    assert domofon["endpoints"][0]["publish_queue"] == "domofon-log"
    # SOAP ma jeden adres: nazwa operacji jedzie w kopercie, więc nie ma jej w URL-u
    brama = next(s for s in data["services"] if s["slug"] == "brama")
    assert brama["base_url"] == "/soap/kamienica/brama"
    assert brama["endpoints"][0]["url"] == "/soap/kamienica/brama"
    assert brama["endpoints"][0]["path"] == "otworz"
    # kanały są przypisane do systemu, nie zgadywane z endpointu
    assert [t["slug"] for t in data["topics"]] == ["windy"]
    assert [q["slug"] for q in data["queues"]] == ["domofon-log"]


async def test_usuniecie_systemu_usuwa_kanaly(client: AsyncClient) -> None:
    resp = await client.post("/api/systems", json={"name": "Kamienica"})
    system = resp.json()
    await client.post("/api/topics", json={"slug": "windy", "system": "kamienica"})
    await client.post("/api/topics", json={"slug": "wspolny"})
    await client.post("/api/queues", json={"slug": "domofon-log", "system": "kamienica"})
    await client.post("/api/queues", json={"slug": "wspolna"})
    resp = await client.delete(f"/api/systems/{system['id']}")
    assert resp.status_code < 300, resp.text
    resp = await client.get("/api/topics")
    assert [t["slug"] for t in resp.json()] == ["wspolny"]
    resp = await client.get("/api/queues")
    assert [q["slug"] for q in resp.json()] == ["wspolna"]


async def test_zmiana_nazwy_systemu(client: AsyncClient) -> None:
    """Nazwę i opis zmienia się po kluczu, klucz zostaje ten sam."""
    resp = await client.put(
        "/api/systems/kamienica",
        json={"name": "Kamienica A", "description": "Domofony i windy"},
    )
    assert resp.status_code == 404, resp.text
    await client.post("/api/systems", json={"name": "Kamienica"})
    resp = await client.put(
        "/api/systems/kamienica",
        json={"name": "Kamienica A", "description": "Domofony i windy"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "Kamienica A"
    assert resp.json()["slug"] == "kamienica"
    assert resp.json()["description"] == "Domofony i windy"


async def test_zmiana_nazwy_api_systemu_przenosi_adres(client: AsyncClient) -> None:
    """Nazwa API to klucz w adresie: po zmianie stary adres oddycha, kanały idą za nowym kluczem."""
    await client.post("/api/systems", json={"name": "Kamienica"})
    await client.post("/api/topics", json={"slug": "windy", "system": "kamienica"})
    renamed = await client.put("/api/systems/kamienica", json={"slug": "Wieża"})
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["slug"] == "wieza"
    assert (await client.get("/api/systems/kamienica")).status_code == 404
    assert (await client.get("/api/systems/wieza")).status_code == 200
    assert (await client.get("/api/topics/windy")).json()["system"] == "wieza"
    await client.post("/api/systems", json={"name": "Magazyn"})
    clash = await client.put("/api/systems/wieza", json={"slug": "magazyn"})
    assert clash.status_code == 409
    assert clash.json()["error"]["code"] == "systems.slug_taken"
    empty = await client.put("/api/systems/wieza", json={"slug": "  "})
    assert empty.status_code == 400


async def test_zmiana_nazwy_api_przenosi_pare_obiektu(client: AsyncClient) -> None:
    """Po zmianie nazwy API obiekt zostaje przypięty pod nowym kluczem, a kanały pary idą nową nazwą."""
    await client.post("/api/systems", json={"name": "Sklep"})
    await client.post("/api/objects", json={"key": "towar", "name": "Towar"})
    await client.post("/api/systems/sklep/objects", json={"key": "towar"})
    renamed = await client.put("/api/systems/sklep", json={"slug": "Butik"})
    assert renamed.status_code == 200, renamed.text
    got = (await client.get("/api/objects/towar")).json()
    assert got["systems"] == ["butik"]
    # kanały pary zmieniają slug wraz z nazwą API: temat z DLT, kolejka z DLQ, exchange
    assert [t["slug"] for t in (await client.get("/api/topics")).json()] == [
        "towar-butik-topic",
        "towar-butik-topic.DLT",
    ]
    assert (await client.get("/api/topics/towar-butik-topic")).json()["system"] == "butik"
    assert (await client.get("/api/topics/towar-butik-topic.DLT")).json()["dead_letter_of"] == (
        "towar-butik-topic"
    )
    assert [q["slug"] for q in (await client.get("/api/queues")).json()] == [
        "towar-butik-queue",
        "towar-butik-queue.dlq",
    ]
    access = (await client.get("/api/systems/butik/access")).json()
    assert {e["name"] for e in access["exchanges"]} == {
        "towar-butik-exchange",
        "towar-butik-queue.dlx",
    }
    resp = await client.post("/mock/butik/towar-rest/towar", json={})
    assert resp.status_code == 201, resp.text
    events = (await client.get("/api/topics/towar-butik-topic/events")).json()
    assert events[0]["payload"]["event"] == "towar.created"
    # odpięcie przez nową nazwę sprząta zasoby całej pary
    resp = await client.delete("/api/systems/butik/objects/towar")
    assert resp.status_code == 200, resp.text
    assert (await client.get("/api/topics")).json() == []
    assert (await client.get("/api/queues")).json() == []
    assert (await client.get("/api/systems/butik/access")).json()["objects"] == []


async def test_endpoint_po_id(client: AsyncClient) -> None:
    """Endpoint można pobrać osobno, bo edytor linkuje go po identyfikatorze."""
    await client.post("/api/systems", json={"name": "Kamienica"})
    service = (
        await client.post("/api/systems/kamienica/services", json={"slug": "domofon"})
    ).json()
    created = (
        await client.post(
            f"/api/services/{service['id']}/endpoints",
            json={"method": "get", "path": "/call"},
        )
    ).json()
    resp = await client.get(f"/api/endpoints/{created['id']}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["method"] == "GET"
    assert resp.json()["path"] == "/call"
    resp = await client.get("/api/endpoints/brak")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "systems.endpoint_not_found"


async def test_endpoint_sciezka_bez_ukosnika(client: AsyncClient) -> None:
    """W REST ścieżka zawsze dostaje „/” z lewej, bo tak powstaje adres mocka."""
    await client.post("/api/systems", json={"name": "Kamienica"})
    service = (
        await client.post("/api/systems/kamienica/services", json={"slug": "domofon"})
    ).json()
    resp = await client.post(
        f"/api/services/{service['id']}/endpoints", json={"method": "get", "path": "polaczenie"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["path"] == "/polaczenie"
    resp = await client.post(
        f"/api/services/{service['id']}/endpoints", json={"method": "get", "path": "  "}
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "app.validation"


async def test_kolizja_sciezki_w_usludze(client: AsyncClient) -> None:
    """Ten sam adres w jednej usłudze to kolizja: inny method wolno, powtórka nie."""
    await client.post("/api/systems", json={"name": "Kamienica"})
    service = (
        await client.post("/api/systems/kamienica/services", json={"slug": "domofon"})
    ).json()
    first = (
        await client.post(
            f"/api/services/{service['id']}/endpoints", json={"method": "get", "path": "/call"}
        )
    ).json()
    resp = await client.post(
        f"/api/services/{service['id']}/endpoints", json={"method": "get", "path": "/call"}
    )
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "systems.path_taken"
    resp = await client.post(
        f"/api/services/{service['id']}/endpoints", json={"method": "post", "path": "/call"}
    )
    assert resp.status_code == 200, resp.text
    # zamiana metody na taką, którą zajmuje już inny endpoint, też jest kolizją
    resp = await client.put(f"/api/endpoints/{first['id']}", json={"method": "POST"})
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "systems.path_taken"


async def test_zmiana_sciezki_endpointu(client: AsyncClient) -> None:
    """Edytor zmienia ścieżkę istniejącego endpointu, adres mocka idzie za nią."""
    await client.post("/api/systems", json={"name": "Kamienica"})
    service = (
        await client.post("/api/systems/kamienica/services", json={"slug": "domofon"})
    ).json()
    created = (
        await client.post(
            f"/api/services/{service['id']}/endpoints", json={"method": "get", "path": "/call"}
        )
    ).json()
    resp = await client.put(
        f"/api/endpoints/{created['id']}", json={"method": "GET", "path": "/polaczenie"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["path"] == "/polaczenie"
    resp = await client.get("/mock/kamienica/domofon/polaczenie")
    assert resp.status_code == 200, resp.text
    resp = await client.get("/mock/kamienica/domofon/call")
    assert resp.status_code == 404


async def test_typ_uslugi_niezmienialny_po_utworzeniu(client: AsyncClient) -> None:
    """REST zostaje REST, SOAP zostaje SOAP. Technologia kanału to plomba, nie ustawienie."""
    await client.post("/api/systems", json={"name": "Kamienica"})
    rest = (
        await client.post(
            "/api/systems/kamienica/services", json={"slug": "domofon", "type": "rest"}
        )
    ).json()
    assert rest["type"] == "rest"
    resp = await client.put(f"/api/services/{rest['id']}", json={"type": "soap"})
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "systems.type_locked"
    assert (await client.get("/api/systems/kamienica/services")).json()[0]["type"] == "rest"
    # ten sam typ w patchu jest idempotentny (nie wywraca)
    resp = await client.put(
        f"/api/services/{rest['id']}", json={"type": "rest", "description": "ok"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["type"] == "rest"
    assert resp.json()["description"] == "ok"
    soap = (
        await client.post("/api/systems/kamienica/services", json={"slug": "brama", "type": "soap"})
    ).json()
    resp = await client.put(f"/api/services/{soap['id']}", json={"type": "rest"})
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "systems.type_locked"


async def test_przypiecie_obiektu_do_systemu(client: AsyncClient) -> None:
    """Obiekt jest systemowo-neutralny: przypięcie generuje pod systemem mock CRUD i kanały pary."""
    await client.post("/api/systems", json={"name": "Sklep"})
    created = await client.post(
        "/api/objects",
        json={"key": "towar", "name": "Towar", "fields": [{"key": "nazwa", "required": True}]},
    )
    assert created.json()["systems"] == []
    resp = await client.post("/api/systems/sklep/objects", json={"key": "towar"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["systems"] == ["sklep"]
    # wydzielony mock CRUD pary działa i publikuje na kanały pary
    resp = await client.post("/mock/sklep/towar-rest/towar", json={"nazwa": "Mleko"})
    assert resp.status_code == 201, resp.text
    resp = await client.get("/api/topics/towar-sklep-topic/events")
    assert resp.json()[0]["payload"]["record"]["nazwa"] == "Mleko"
    # obiekt w zestawie dostępu systemu widać
    access = (await client.get("/api/systems/sklep/access")).json()
    assert [o["key"] for o in access["objects"]] == ["towar"]
    assert [t["slug"] for t in access["topics"]] == ["towar-sklep-topic", "towar-sklep-topic.DLT"]


async def test_ten_obiekt_w_dwoch_systemach(client: AsyncClient) -> None:
    """Ten sam obiekt można przypiąć do wielu systemów; odpięcie kasuje tylko zasoby tej pary."""
    await client.post("/api/systems", json={"name": "Sklep"})
    await client.post("/api/systems", json={"name": "Magazyn"})
    await client.post("/api/objects", json={"key": "towar", "name": "Towar"})
    await client.post("/api/systems/sklep/objects", json={"key": "towar"})
    resp = await client.post("/api/systems/magazyn/objects", json={"key": "towar"})
    assert resp.json()["systems"] == ["sklep", "magazyn"]
    assert [t["slug"] for t in (await client.get("/api/topics")).json()] == [
        "towar-magazyn-topic",
        "towar-magazyn-topic.DLT",
        "towar-sklep-topic",
        "towar-sklep-topic.DLT",
    ]
    resp = await client.delete("/api/systems/sklep/objects/towar")
    assert resp.status_code == 200, resp.text
    obj = (await client.get("/api/objects/towar")).json()
    assert obj["systems"] == ["magazyn"]
    assert [t["slug"] for t in (await client.get("/api/topics")).json()] == [
        "towar-magazyn-topic",
        "towar-magazyn-topic.DLT",
    ]
    assert [q["slug"] for q in (await client.get("/api/queues")).json()] == [
        "towar-magazyn-queue",
        "towar-magazyn-queue.dlq",
    ]
    # mock odpiętej pary zniknął, druga para działa
    resp = await client.get("/mock/sklep/towar-rest/towar")
    assert resp.status_code == 404
    resp = await client.get("/mock/magazyn/towar-rest/towar")
    assert resp.status_code == 200, resp.text


async def test_edycja_pola_aktualizuje_wszystkie_pary(client: AsyncClient) -> None:
    """Edycja definicji obiektu synchronizuje wygenerowane endpointy w każdym z systemów."""
    await client.post("/api/systems", json={"name": "Sklep"})
    await client.post("/api/systems", json={"name": "Magazyn"})
    obj = (await client.post("/api/objects", json={"key": "towar", "name": "Towar"})).json()
    await client.post("/api/systems/sklep/objects", json={"key": "towar"})
    await client.post("/api/systems/magazyn/objects", json={"key": "towar"})
    # pola pary są jeszcze puste — z żądania nic się nie mapuje na rekord
    resp = await client.post("/mock/sklep/towar-rest/towar", json={"nazwa": "Mleko"})
    assert resp.status_code == 201, resp.text
    assert "nazwa" not in resp.json()
    resp = await client.put(
        f"/api/objects/{obj['id']}",
        json={"fields": [{"key": "nazwa", "required": True}, {"key": "cena", "type": "number"}]},
    )
    assert resp.status_code == 200, resp.text
    # po edycji oba pola mapują się już w mocku drugiego systemu
    resp = await client.post("/mock/magazyn/towar-rest/towar", json={"nazwa": "Chleb", "cena": 3})
    assert resp.status_code == 201, resp.text
    assert resp.json()["nazwa"] == "Chleb" and float(resp.json()["cena"]) == 3.0


async def test_kontrakt_systemu_dla_widoku(client: AsyncClient) -> None:
    """Widok systemu dostaje wszystko, co freerest wystawia: adresy, stan, pochodzenie, brokery."""
    await client.post("/api/systems", json={"name": "Sklep"})
    await client.post("/api/objects", json={"key": "towar", "systems": ["sklep"]})
    access = (await client.get("/api/systems/sklep/access")).json()
    assert access["api_base"] == "http://test"
    assert access["brokers"] == {
        "kafka": "",
        "kafka_error": "",
        "rabbitmq": "",
        "rabbitmq_error": "",
    }
    rest = next(s for s in access["services"] if s["type"] == "rest")
    assert rest["fault_mode"] == "ok" and rest["managed_object"] == "towar"
    assert {e["fault_mode"] for e in rest["endpoints"]} == {"ok"}
    assert {e["name"] for e in access["exchanges"]} == {
        "towar-sklep-exchange",
        "towar-sklep-queue.dlx",
    }


async def test_adresy_brokerow_globalne(client: AsyncClient) -> None:
    """Adresy brokerów i API są globalne — do wklejenia w klienta nie trzeba znać systemu."""
    resp = await client.get("/api/brokers")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["api_base"] == "http://test"
    assert {"kafka", "kafka_error", "rabbitmq", "rabbitmq_error"} <= set(data)


async def test_restart_brokerow_z_ustawien(client: AsyncClient) -> None:
    """Przycisk „Uruchom ponownie” w Ustawieniach: brokery wstają od nowa i status wraca bez błędu."""
    from app.brokers import stop_brokers
    from app.core.config import get_settings

    settings = get_settings()
    old = settings.kafka_port, settings.amqp_port
    settings.kafka_port, settings.amqp_port = 0, 0  # wyłączone: restart nic nie wiąże
    try:
        resp = await client.post("/api/brokers/restart")
        assert resp.status_code == 200, resp.text
        assert resp.json()["kafka"] == "" and resp.json()["rabbitmq"] == ""
    finally:
        settings.kafka_port, settings.amqp_port = old
        await stop_brokers()


async def test_zmiana_nazwy_uslugi_przenosi_adres_i_pilnuje_unikalnosci(
    client: AsyncClient,
) -> None:
    await client.post("/api/systems", json={"name": "bank"})
    a = (await client.post("/api/systems/bank/services", json={"slug": "konta"})).json()
    await client.post("/api/systems/bank/services", json={"slug": "karty"})
    renamed = await client.put(f"/api/services/{a['id']}", json={"slug": "Rachunki"})
    assert renamed.status_code == 200
    assert renamed.json()["slug"] == "rachunki"
    clash = await client.put(f"/api/services/{a['id']}", json={"slug": "karty"})
    assert clash.status_code == 409
    assert clash.json()["error"]["code"] == "systems.slug_taken"
    typed = await client.put(f"/api/services/{a['id']}", json={"type": "soap"})
    assert typed.status_code == 409


def test_adres_publiczny_zamiast_localhost(monkeypatch) -> None:
    import socket

    from app.core.config import get_settings
    from modules.systems.access import public_base

    monkeypatch.setattr(socket, "gethostname", lambda: "stacja-7")
    assert public_base("http://localhost:5190") == f"http://stacja-7:{get_settings().api_port}"
    assert public_base("http://10.0.0.5:8300/") == "http://10.0.0.5:8300"
    monkeypatch.setattr(get_settings(), "public_host", "freerest.lan")
    assert public_base("http://127.0.0.1:8300") == f"http://freerest.lan:{get_settings().api_port}"
