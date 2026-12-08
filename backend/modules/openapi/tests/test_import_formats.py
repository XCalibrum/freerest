"""Przećwiczenie importu różnych formatów (W3): plik z `samples/` → import przez API → wywołania
jak z prawdziwego klienta. Kontrakt z definicji (nazwy pól, statusy, kształt odpowiedzi) zostaje."""

import re
from pathlib import Path

from httpx import AsyncClient

SAMPLES = Path(__file__).parent / "samples"


async def _import(client: AsyncClient, sample: str, system: str) -> dict:
    definition = (SAMPLES / sample).read_text(encoding="utf-8")
    resp = await client.post(
        "/api/openapi/import", json={"definition": definition, "system": system}
    )
    assert resp.status_code == 200, resp.text
    return (await client.get(f"/api/packages/{system}/export")).json()


async def test_openapi3_yaml_petstore_crud_i_akcje(client: AsyncClient) -> None:
    pkg = await _import(client, "petstore-openapi3.yaml", "pets")
    assert pkg["system"]["name"] == "Petstore Plus"
    pet = next(o for o in pkg["objects"] if o["key"] == "pet")
    assert {f["key"]: f["type"] for f in pet["fields"]}["birthDate"] == "date"
    base = "/mock/pets/pets"
    resp = await client.post(
        f"{base}/pets", json={"name": "Burek", "birthDate": "2020-05-01", "owner": {"name": "Ala"}}
    )
    assert resp.status_code == 201, resp.text
    created = resp.json()
    assert created["name"] == "Burek" and created["birthDate"] == "2020-05-01"
    assert created["owner"] == {"name": "Ala"}  # zagnieżdżony obiekt bez spłaszczania
    assert (
        await client.post(f"{base}/pets", json={"tag": "x"})
    ).status_code == 400  # name wymagane
    listing = (await client.get(f"{base}/pets")).json()
    assert isinstance(listing, list) and listing[0]["id"] == created["id"]
    pid = created["id"]
    assert (await client.get(f"{base}/pets/{pid}")).json()["name"] == "Burek"
    resp = await client.put(f"{base}/pets/{pid}", json={"name": "Reksio"})
    assert resp.status_code == 200 and resp.json()["name"] == "Reksio"
    resp = await client.delete(f"{base}/pets/{pid}")
    assert resp.status_code == 204 and resp.content == b""
    assert (await client.get(f"{base}/pets/{pid}")).status_code == 404
    resp = await client.post(f"{base}/pets/{pid}/vaccinate")
    assert resp.json() == {"status": "zaszczepione", "nextVisit": "2027-01-01"}
    assert (await client.get(f"{base}/health")).json() == {"status": "UP"}


async def test_swagger2_json_orders(client: AsyncClient) -> None:
    pkg = await _import(client, "orders-swagger2.json", "orders")
    assert "https://orders.example.com/api" in pkg["system"]["description"]
    base = "/mock/orders/orders/orders"
    a = await client.post(
        base, json={"customerId": "C1", "amount": 10.5, "items": [{"sku": "A", "qty": 2}]}
    )
    assert a.status_code == 201, a.text
    assert a.json()["items"] == [{"sku": "A", "qty": 2}]
    await client.post(base, json={"customerId": "C2", "amount": 3})
    assert (await client.post(base, json={"amount": 1})).status_code == 400  # customerId wymagane
    only_c1 = (await client.get(base, params={"customerId": "C1"})).json()
    assert [o["customerId"] for o in only_c1] == ["C1"]
    oid = a.json()["id"]
    resp = await client.patch(f"{base}/{oid}", json={"paid": True})
    assert resp.json()["paid"] is True and resp.json()["customerId"] == "C1"
    assert (await client.delete(f"{base}/{oid}")).status_code == 204


async def test_openapi31_json_przyklad_odpowiedzi(client: AsyncClient) -> None:
    await _import(client, "notifications-openapi31.json", "notify")
    resp = await client.post(
        "/mock/notify/notify/notifications", json={"to": "+48600", "channel": "sms", "text": None}
    )
    assert resp.status_code == 202, resp.text
    assert resp.json() == {"accepted": True, "ticket": "N-1"}
    resp = await client.post(
        "/mock/notify/notify/notifications", json={"to": "x", "channel": "fax"}
    )
    assert resp.status_code == 400  # enum z definicji pilnowany przez pole typu choice


def _env(ns: str, body: str) -> str:
    return (
        f'<s:Envelope xmlns:s="{ns}" xmlns:k="urn:bank:konta"><s:Body>{body}</s:Body></s:Envelope>'
    )


async def test_wsdl11_soap11_i_soap12(client: AsyncClient) -> None:
    pkg = await _import(client, "bank-wsdl11.xml", "konta")
    assert pkg["system"]["name"] == "KontaService"
    objects = {o["key"] for o in (await client.get("/api/objects")).json()}
    assert objects == {"adres", "rachunek"}  # typy danych z XSD (bez kopert żądań/odpowiedzi)
    ep = next(e for e in pkg["endpoints"] if e["path"] == "OtworzRachunek")
    assert ep["spec"]["soap_action"] == "urn:bank:konta/OtworzRachunek"
    soap11 = "http://schemas.xmlsoap.org/soap/envelope/"
    resp = await client.post(
        "/soap/konta/konta",
        content=_env(
            soap11, "<k:OtworzRachunek><k:wlasciciel>Jan</k:wlasciciel></k:OtworzRachunek>"
        ),
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/xml")
    assert re.search(r"<ns:Rachunek><ns:numer>.*<ns:adres><ns:ulica>", resp.text)
    # SOAP 1.2: ta sama operacja, odpowiedź i Fault w kopercie 1.2
    soap12 = "http://www.w3.org/2003/05/soap-envelope"
    resp = await client.post(
        "/soap/konta/konta",
        content=_env(soap12, "<k:PobierzSaldo><k:numer>PL1</k:numer></k:PobierzSaldo>"),
    )
    assert resp.headers["content-type"].startswith("application/soap+xml")
    assert soap12 in resp.text and "<ns:saldo>0</ns:saldo>" in resp.text
    resp = await client.post("/soap/konta/konta", content=_env(soap12, "<k:PobierzSaldo/>"))
    assert resp.status_code == 400
    assert "<soap:Value>soap:Sender</soap:Value>" in resp.text


async def test_asyncapi2_kafka_tematy_z_konfiguracja_i_schematem(client: AsyncClient) -> None:
    await client.post("/api/systems", json={"name": "Users"})
    definition = (SAMPLES / "users-asyncapi2-kafka.yaml").read_text(encoding="utf-8")
    resp = await client.post(
        "/api/openapi/import", json={"definition": definition, "system": "users"}
    )
    assert resp.status_code == 200, resp.text
    topic = (await client.get("/api/topics/user.signedup")).json()
    assert topic["system"] == "users"
    assert topic["config"]["partitions"] == 6 and topic["config"]["retention_ms"] == 86400000
    assert (await client.get("/api/topics/user.profile")).json()["config"][
        "cleanup_policy"
    ] == "compact"
    resp = await client.post(
        "/api/topics/user.signedup/publish", json={"payload": {"userId": "u1"}}
    )
    assert resp.status_code == 400  # brak email — schemat payloadu z AsyncAPI
    resp = await client.post(
        "/api/topics/user.signedup/publish",
        json={"payload": {"userId": "u1", "email": "a@b.pl"}, "key": "u1"},
    )
    assert resp.status_code == 200 and resp.json()["partition"] in range(6)


async def test_asyncapi3_amqp_exchange_kolejki_i_routing(client: AsyncClient) -> None:
    definition = (SAMPLES / "billing-asyncapi3-amqp.yaml").read_text(encoding="utf-8")
    resp = await client.post(
        "/api/openapi/import", json={"definition": definition, "system": "billing"}
    )
    assert resp.status_code == 200, resp.text
    queues = [q["slug"] for q in (await client.get("/api/queues?system=billing")).json()]
    assert queues == ["billing.invoices", "billing.payment.failed"]
    resp = await client.post(
        "/api/exchanges/billing/publish",
        json={"routing_key": "billing.invoice.issued", "payload": {"invoiceId": "F1"}},
    )
    assert resp.json()["routed"] == ["billing.invoices"]
