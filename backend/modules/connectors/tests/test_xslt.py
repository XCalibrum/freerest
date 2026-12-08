"""XSLT w połączeniu: żądanie i odpowiedź, SOAP po obu stronach, blokady i maskowanie."""

import httpx
import pytest
from httpx import AsyncClient

from app.core import outbound
from modules.connectors.tests.helpers import EX_OP, connector
from modules.mapping import XsltError, compile_xslt, from_xml, mask_xml, to_xml

XSL = '<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">{}</xsl:stylesheet>'
REQUEST = XSL.format(
    '<xsl:template match="/request">'
    '<f:Invoice xmlns:f="urn:fin"><f:pesel><xsl:value-of select="body/pesel"/></f:pesel>'
    '<f:total><xsl:value-of select="sum(body/lines/amount)"/></f:total></f:Invoice>'
    "</xsl:template>"
)
RESPONSE = XSL.format(
    '<xsl:template match="/*"><result><number><xsl:value-of select="*[local-name()=&quot;nr&quot;]"/></number>'
    '<ids json="array"><id json="number">1</id></ids></result></xsl:template>'
)
REPLY = (
    '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
    '<f:InvoiceResponse xmlns:f="urn:fin"><f:nr>FV/1</f:nr></f:InvoiceResponse></s:Body></s:Envelope>'
)


def test_json_xml_w_obie_strony() -> None:
    xml = to_xml("r", {"a": [1, 2], "b": {"c d": True}, "e": None})
    assert xml == "<r><a>1</a><a>2</a><b><c_d>true</c_d></b><e/></r>"
    assert from_xml(xml) == {"a": ["1", "2"], "b": {"c_d": "true"}, "e": ""}
    assert from_xml('<r><n json="number">2.5</n><x json="null"/></r>') == {"n": 2.5, "x": None}


@pytest.mark.parametrize(
    "sheet",
    [
        "<nie-xml",
        XSL.format('<xsl:include href="file:///etc/passwd"/>'),
        '<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>' + XSL.format("&e;"),
    ],
)
def test_niebezpieczny_albo_zly_arkusz_odrzucony(sheet: str) -> None:
    with pytest.raises(XsltError):
        compile_xslt(sheet)


def test_maskowanie_xml() -> None:
    assert "90010112345" not in mask_xml("<a><pesel>90010112345</pesel></a>", {"pesel"})
    assert mask_xml("zwykły tekst", {"pesel"}) == "zwykły tekst"


async def test_rest_na_soap_przez_xslt(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []

    def target(request: httpx.Request) -> httpx.Response:
        sent.append(request.content.decode())
        return httpx.Response(200, text=REPLY, headers={"content-type": "text/xml"})

    monkeypatch.setattr(outbound, "transport", httpx.MockTransport(target))
    body = connector(
        exposed_op={"request": {"pesel": "90010112345"}, "masked": ["pesel"]},
        target={"kind": "soap", "url": "http://c.local/ws"},
        target_op={"operation": "Invoice"},
        route={"request_xslt": {"content": REQUEST}, "response_xslt": {"content": RESPONSE}},
    )
    resp = await client.post("/api/connectors", json=body)
    assert resp.status_code == 201, resp.text
    assert resp.json()["routes"][0]["request_xslt"]["name"] == "mapping.xsl"
    resp = await client.post(
        "/connect/zam/api/orders",
        json={"pesel": "90010112345", "lines": [{"amount": 2}, {"amount": 3}]},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"number": "FV/1", "ids": [1]}
    assert "<f:total>5</f:total>" in sent[0] and "<soap:Body><f:Invoice" in sent[0]
    runs = (await client.get("/api/connectors/zam/runs")).json()
    assert "90010112345" not in str(runs)

    preview = await client.post(
        f"/api/connectors/zam/xslt/{EX_OP}/zadanie", json={"content": REQUEST}
    )
    assert preview.json()["input"].startswith("<request><body><pesel>")
    bad = await client.post(f"/api/connectors/zam/xslt/{EX_OP}/zadanie", json={"content": "<x"})
    assert bad.status_code == 400


async def test_zly_arkusz_blokuje_zapis(client: AsyncClient) -> None:
    body = connector(route={"request_xslt": {"content": "<x/>"}})
    resp = await client.post("/api/connectors", json=body)
    assert resp.status_code == 400
    assert any(i.startswith("routes[0].request_xslt") for i in resp.json()["error"]["issues"])
