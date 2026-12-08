"""Kontrakt endpointu: na tym polegają edytor i tester UI — kształt odpowiedzi i semantyka `spec`.

Testy trzymają obie strony w jednym miejscu: zmiana klucza w `spec_json` albo w kształcie
odpowiedzi musi tu zapłonąć, zanim rozjedzie się z tym, co czyta interpreter i co rysuje front.
"""

from typing import Any

from httpx import AsyncClient


async def rest_service(
    client: AsyncClient, system: str = "aml", service: str = "aml"
) -> dict[str, Any]:
    """System i usługa REST dokładnie tak, jak tworzy je UI (nazwa systemu staje się kluczem)."""
    await client.post("/api/systems", json={"name": system, "description": ""})
    resp = await client.post(
        f"/api/systems/{system}/services", json={"slug": service, "type": "rest"}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_ksztalt_endpointu_ktory_rysuje_edytor(client: AsyncClient) -> None:
    """Edytor czyta dokładnie te pola i nic ponad to — każdy nowy klucz musi być tu zapisany."""
    service = await rest_service(client)
    created = (
        await client.post(
            f"/api/services/{service['id']}/endpoints",
            json={
                "method": "get",
                "path": "witanie",
                "spec": {"success": {"status": 200, "body": {}}},
            },
        )
    ).json()
    assert set(created) == {
        "id",
        "service_id",
        "method",
        "path",
        "spec",
        "managed_object",
        "readonly",
    }
    assert created["method"] == "GET"
    assert created["path"] == "/witanie"
    resp = await client.get(f"/api/endpoints/{created['id']}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["spec"]["success"] == {"status": 200, "body": {}}


async def test_auth_wylaczona_kiedy_nie_czego_pilnowac(client: AsyncClient) -> None:
    """Świeży endpoint ma pusty `auth` i nikt o klucz nie pyta — dopiero nagłówek włącza pilnowanie."""
    service = await rest_service(client)
    ep = (
        await client.post(
            f"/api/services/{service['id']}/endpoints", json={"method": "get", "path": "/witanie"}
        )
    ).json()
    assert ep["spec"] == {"auth": {}}
    resp = await client.get("/mock/aml/aml/witanie")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {}


async def test_auth_pilnuje_wartosci_i_kodu_z_spec(client: AsyncClient) -> None:
    """`auth.header`/`expected` to dosłowne porównanie, `fail_*` ustawiają odpowiedź odmowy."""
    service = await rest_service(client)
    ep = (
        await client.post(
            f"/api/services/{service['id']}/endpoints", json={"method": "get", "path": "/witanie"}
        )
    ).json()
    resp = await client.put(
        f"/api/endpoints/{ep['id']}",
        json={
            "spec": {
                "auth": {
                    "header": "x-klucz",
                    "expected": "a1",
                    "fail_status": 403,
                    "fail_code": "aml.denied",
                    "fail_message": "Brak dostępu.",
                },
                "success": {"status": 200, "body": {"witaj": "cześć"}},
            }
        },
    )
    assert resp.status_code == 200, resp.text
    resp = await client.get("/mock/aml/aml/witanie")
    assert resp.status_code == 403, resp.text
    assert resp.json()["error"]["code"] == "aml.denied"
    resp = await client.get("/mock/aml/aml/witanie", headers={"x-klucz": "a1"})
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"witaj": "cześć"}


async def test_status_i_cialo_z_spec_success(client: AsyncClient) -> None:
    """Mock oddaje `success.status` i `success.body`, z podstawionymi {{request.*}} i {{uuid}}."""
    service = await rest_service(client)
    await client.post(
        f"/api/services/{service['id']}/endpoints",
        json={
            "method": "post",
            "path": "/echo",
            "spec": {
                "success": {
                    "status": 201,
                    "body": {"echo": "{{request.body.pole}}", "id": "{{uuid}}"},
                }
            },
        },
    )
    resp = await client.post("/mock/aml/aml/echo", json={"pole": "wartość"})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["echo"] == "wartość"
    assert len(body["id"]) == 32


async def test_delay_wpisany_po_ludzku_nie_psuje_mocka(client: AsyncClient) -> None:
    """Opóźnienie przepisuje człowiek w polu: zapis bez liczb traktujemy jako brak opóźnienia."""
    service = await rest_service(client)
    await client.post(
        f"/api/services/{service['id']}/endpoints",
        json={
            "method": "get",
            "path": "/witanie",
            "spec": {"delay": "trochę", "success": {"status": 200, "body": {"witaj": "cześć"}}},
        },
    )
    resp = await client.get("/mock/aml/aml/witanie")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"witaj": "cześć"}


async def test_publish_z_endpointu_trafia_do_tematu_i_kolejki(client: AsyncClient) -> None:
    """Temat i kolejka przypisane do systemu dostają payload endpointu — tego pokazuje kolumna „publikuje”."""
    service = await rest_service(client)
    await client.post("/api/topics", json={"slug": "wiadomosc", "system": "aml"})
    await client.post("/api/queues", json={"slug": "przychodzace", "system": "aml"})
    await client.post(
        f"/api/services/{service['id']}/endpoints",
        json={
            "method": "post",
            "path": "/echo",
            "spec": {
                "success": {"status": 200, "body": {}},
                "publish": {
                    "topic": "wiadomosc",
                    "queue": "przychodzace",
                    "payload": {"kto": "{{request.body.kto}}"},
                },
            },
        },
    )
    resp = await client.post("/mock/aml/aml/echo", json={"kto": "anna"})
    assert resp.status_code == 200, resp.text
    events = (await client.get("/api/topics/wiadomosc/events")).json()
    assert events[0]["payload"] == {"kto": "anna"}
    messages = (await client.get("/api/queues/przychodzace/messages")).json()
    assert messages[0]["payload"] == {"kto": "anna"}
