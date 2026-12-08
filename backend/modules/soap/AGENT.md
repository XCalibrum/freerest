# R09 — soap

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.6.0 · **Źródło:** nowy

## (a) Cel
Parsowanie kopert SOAP 1.x i budowanie odpowiedzi SOAP (sukces/fault).

## (b) Kontrakt
- **provides:** `parse_envelope`, `render_success`, `render_fault`.

## (c) Jak działa
1. `parse_envelope` zwraca (operacja, mapa pól Body) bez prefiksów namespace w kluczach.
2. `render_success` owija dane w `Envelope>Body><operacja>Response`, wartości jako XML.
3. `render_fault` buduje standardowy `soap:Fault`.

## (d) Granice
- Bez schematu WSDL, bez uwierzytelniania transportowego.

## (e) Kryteria akceptacji i testy
- [x] testy przez runtime (SOAP round-trip)
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/runtime`

## (f) Referencje
- Plan realizacji: Faza 3
