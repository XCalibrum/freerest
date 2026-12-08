# CHANGELOG — soap

## 0.6.0 (2026-12-07)
- `wrap_envelope`: koperta wokół gotowego XML.

## 0.5.0
- `render_request(..., soap_version)`: koperta żądania także w SOAP 1.2.
- `parse_response(xml)`: odpowiedź innego systemu jako `{version, operation, body, fault}`, Fault 1.1 i 1.2
  (`code` bez prefiksu, `string`, `detail`). Używają łączniki (R20) przy celu SOAP.

## 0.4.0
- `render_request(operation, data, namespace)`: koperta żądania SOAP 1.1 document/literal (dla wysyłki zwrotnej). Wartości logiczne jako `true`/`false`, `None` jako pusty element.

## 0.3.0
- SOAP 1.2: wersja odpowiedzi wg koperty żądania (use_version_of), Fault 1.2 (Code/Reason, Sender/Receiver), application/soap+xml; odpowiedź doc/literal — pola słownika wprost w elemencie Response (bez return).

## 0.2.0
- `render_fault(..., server=True)` daje `faultcode` `soap:Server` dla błędów 5xx.

## 0.1.0
- Parsowanie kopert i budowanie odpowiedzi SOAP.
