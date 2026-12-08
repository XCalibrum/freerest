"""Testy importu OpenAPI: konwersja, podgląd i działający mock po imporcie."""

from httpx import AsyncClient

DEFINICJA = """
openapi: 3.0.0
info:
  title: Faktury
  version: "1"
paths:
  /invoices:
    post:
      operationId: createInvoice
      requestBody:
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/Invoice'
      responses:
        '201':
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Invoice'
    get:
      operationId: listInvoices
      responses:
        '200':
          content:
            application/json:
              schema:
                type: array
                items:
                  $ref: '#/components/schemas/Invoice'
  /invoices/{id}:
    get:
      operationId: getInvoice
      parameters:
        - name: id
          in: path
          required: true
      responses:
        '200':
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Invoice'
components:
  schemas:
    Invoice:
      required: [number]
      properties:
        number:
          type: string
        amount:
          type: number
"""


async def test_podglad_bez_zapisu(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/openapi/preview", json={"definition": DEFINICJA, "system": "faktury"}
    )
    assert resp.status_code == 200, resp.text
    pkg = resp.json()
    assert pkg["system"]["slug"] == "faktury"
    assert [o["key"] for o in pkg["objects"]] == ["invoice"]
    assert len(pkg["endpoints"]) == 3


async def test_import_i_dzialajacy_mock(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/openapi/import",
        json={"definition": DEFINICJA, "system": "faktury", "name": "Faktury"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"slug": "faktury", "name": "Faktury", "installed": True}

    resp = await client.post(
        "/mock/faktury/faktury/invoices", json={"number": "FV/1", "amount": 10}
    )
    assert resp.status_code == 201, resp.text
    created = resp.json()
    assert created["id"]

    resp = await client.get(f"/mock/faktury/faktury/invoices/{created['id']}")
    assert resp.status_code == 200
    assert resp.json() == {"id": created["id"], "number": "FV/1", "amount": 10}

    # kontrakt z definicji: lista to tablica Invoice, nie opakowanie
    resp = await client.get("/mock/faktury/faktury/invoices")
    assert resp.status_code == 200
    assert resp.json()[0]["number"] == "FV/1"


async def test_import_bez_klucza_systemu(client: AsyncClient) -> None:
    resp = await client.post("/api/openapi/import", json={"definition": DEFINICJA, "system": ""})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "app.validation"


WSDL = """<?xml version="1.0"?>
<wsdl:definitions xmlns:wsdl="http://schemas.xmlsoap.org/wsdl/"
    xmlns:xs="http://www.w3.org/2001/XMLSchema"
    xmlns:tns="urn:freerest:kamienica">
  <wsdl:types>
    <xs:schema targetNamespace="urn:freerest:kamienica">
      <xs:complexType name="Wplata">
        <xs:sequence>
          <xs:element name="kwota" type="xs:decimal"/>
          <xs:element name="tytul" type="xs:string" minOccurs="0"/>
        </xs:sequence>
      </xs:complexType>
      <xs:element name="wplata" type="tns:Wplata"/>
    </xs:schema>
  </wsdl:types>
  <wsdl:message name="przyjmijWplateIn">
    <wsdl:part name="parameters" element="tns:wplata"/>
  </wsdl:message>
  <wsdl:message name="przyjmijWplateOut">
    <wsdl:part name="parameters" element="tns:wplata"/>
  </wsdl:message>
  <wsdl:portType name="KamienicaPort">
    <wsdl:operation name="przyjmijWplate">
      <wsdl:input message="tns:przyjmijWplateIn"/>
      <wsdl:output message="tns:przyjmijWplateOut"/>
    </wsdl:operation>
  </wsdl:portType>
  <wsdl:service name="Kamienica"/>
</wsdl:definitions>
"""


def koperta(operacja: str, fields: dict[str, str]) -> str:
    body = "".join(f"<ns:{k}>{v}</ns:{k}>" for k, v in fields.items())
    return (
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
        'xmlns:ns="urn:freerest"><soap:Body>'
        f"<ns:{operacja}>{body}</ns:{operacja}>"
        "</soap:Body></soap:Envelope>"
    )


async def test_wsdl_import_i_dzialajacy_mock_soap(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/openapi/preview", json={"definition": WSDL, "system": "kamienica"}
    )
    assert resp.status_code == 200, resp.text
    pkg = resp.json()
    assert pkg["services"] == [{"slug": "kamienica", "type": "soap"}]
    assert pkg["objects"][0]["key"] == "wplata"
    assert pkg["objects"][0]["fields"] == [
        {"key": "kwota", "label": "kwota", "type": "number", "required": True},
        {"key": "tytul", "label": "tytul", "type": "text", "required": False},
    ]
    assert resp.json()["endpoints"][0]["path"] == "przyjmijWplate"

    resp = await client.post(
        "/api/openapi/import", json={"definition": WSDL, "system": "kamienica"}
    )
    assert resp.status_code == 200, resp.text
    resp = await client.post(
        "/soap/kamienica/kamienica",
        content=koperta("przyjmijWplate", {"kwota": "10", "tytul": "czynsz"}),
        headers={"content-type": "text/xml"},
    )
    assert resp.status_code == 200, resp.text
    assert "<ns:kwota>10</ns:kwota>" in resp.text
    assert "<ns:tytul>czynsz</ns:tytul>" in resp.text
    # walidacja z importu działa: brak wymaganego pola to Fault
    resp = await client.post(
        "/soap/kamienica/kamienica",
        content=koperta("przyjmijWplate", {"tytul": "bez kwoty"}),
        headers={"content-type": "text/xml"},
    )
    assert resp.status_code == 400
    assert "brak parametru: kwota" in resp.text


async def test_roundtrip_eksport_import_daje_ten_sam_model(client: AsyncClient) -> None:
    """Import definicji → eksport paczki → ponowny import → identyczny eksport (W3)."""
    await client.post("/api/openapi/import", json={"definition": WSDL, "system": "kamienica"})
    exp1 = (await client.get("/api/packages/kamienica/export")).json()
    assert exp1["endpoints"][0]["path"] == "przyjmijWplate"
    again = await client.post("/api/packages/import", json=exp1)
    assert again.status_code == 200, again.text
    exp2 = (await client.get("/api/packages/kamienica/export")).json()
    assert exp2 == exp1
