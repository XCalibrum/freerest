# CHANGELOG — runtime

## 0.13.0
- Zapis zagnieżdżony w zachowaniach `create`/`update` (REST i SOAP): relacje w ciele żądania; odpowiedź niesie zapisane relacje.
- Zdarzenia agregatu (`aggregates.py`): zmiana pozycji przez mock publikuje `{obiekt}.changed` z rekordem nadrzędnym na kanałach jego pary (w systemie wywołanego mocka, a gdy go tam nie ma — wszystkich). Odmowa kanału nie psuje odpowiedzi.

## 0.12.0
- `publish.expand`: zdezaktualizowana podścieżka (np. `order-product.supplier` po usunięciu pola) jest pomijana, reszta wzbogacenia zostaje — wcześniej cały komunikat tracił relacje.

## 0.11.0
- Zachowania `get`/`list`: `expand` (stała lista w spec) i `expand_from_request` (`?expand=` REST, element `<expand>` SOAP); `expand`, `limit`, `offset` nie są filtrami listy.
- Nowe zachowanie `related` (`object`, `id`, `relation`): sub-zasób relacji — jeden rekord (pusta referencja → 404) albo lista z filtrami, `limit`/`offset` i własnym `expand`.
- `publish.expand`: rekord w ładunku tematu/kolejki/webhooka rozwijany o relacje (odpowiedź mocka bez zmian; relacja, której już nie ma, jest pomijana).
- Dobór endpointu REST po konkretności: dokładna liczba segmentów, potem liczba stałych segmentów — `/order/{id}/client` wygrywa z chłonącym `/order/{id}`.

## 0.10.0
- Publiczne `record_access`: łączniki (R20) zapisują wejścia w „Kto się łączy” jako rodzaj `connector`.

## 0.12.0
- Router mocków (`/mock/**`) akceptuje metodę HTTP `QUERY` z OpenAPI 3.2 — endpointy zaimportowane z definicji 3.2 (np. „3.2-query-example”) odpowiadają na `QUERY` tak jak na inne metody.

## 0.11.0
- `GET /api/systems/{slug}/activity` przyjmuje `offset` (obok `limit`) — kolejne okna logu na stronicę (karta „Kto się łączy”, przycisk „Pokaż więcej”). Offset działa na każdym źródle (REST/SOAP, tematy, kolejki) osobno.

## 0.10.0
- `match_path`: kończący parametr ścieżki chłonie dalsze segmenty (`/customers/{id}` pasuje do `/customers/80-100/Kowalski` → `id = "80-100/Kowalski"`). Złożone identyfikatory obiektów działają w mockach bez zmiany wygenerowanych endpointów.

## 0.9.0
- Opóźnienie przyjmuje jednostki: `200` (ms), `2s`, `1,5 s`, `250ms`, `1min`, zakresy `100-300`, `1-3s`, `500ms-2s`. Wcześniej `2s` dawało 0 i mock nie czekał.
- Własne ciało awarii (JSON z bindingami `{{error.*}}` albo koperta XML dla SOAP) i szablon błędów usługi stosowany w `_finish` do każdej standardowej odpowiedzi `{"error": ...}` ze statusem ≥ 400.
- Binding `{{error.status|code|message|issues}}` w szablonach.

## 0.8.0
- Wysyłka zwrotna `publish.webhook` (`webhook.py`): po udanym żądaniu ten sam ładunek co publikacja na temat i kolejkę idzie POST-em do zewnętrznego adresu jako JSON albo koperta SOAP 1.1 (`format: soap`, `operation`, `namespace`, opcjonalne `headers`). Błąd odbiorcy nie zmienia odpowiedzi mocka, wynik (status, 0 = brak połączenia) jest w logu „Kto się łączy” jako `webhook`, adres bez tokena (ostatni długi segment zamaskowany).

## 0.7.0
- Refaktor bez zmiany zachowania: `behavior.py` (run_behavior) i `respond.py` (odpowiedzi, CallLog) wydzielone z dispatcher.py (455 → 318 linii).
- Odpowiedź bez treści dla 204/304 albo ciała null; content-type SOAP 1.2; wersja SOAP ustawiana na żądanie.

## 0.6.0
- W1/W7: aktywność systemu pokazuje podłączonych konsumentów (grupy Kafki, konsumenci kolejek); publish z endpointu przyjmuje key i headers (szablony).

## 0.5.0
- W6: placeholdery przyjmują myślnik (`{{request.header.x-tenant}}` — wcześniej nagłówki z myślnikiem nie wiązały się); testy akceptacyjne bindowania REST/SOAP/publish (`tests/test_binding.py`).
- W5: `faults.py` — tryb awarii usługi wygrywa, inaczej tryb endpointu; timeout czeka i zwraca 504, slow opóźnia normalną odpowiedź, reset zrywa połączenie w trakcie odpowiedzi (`DroppedConnection`).

## 0.4.0
- Eksport `render_template` i `Ctx` dla generatora (W4); nowe wartości szablonu `{{seq}}` i `{{random}}`.

## 0.3.0
- W1 „kto jest podłączony”: każde żądanie do mocka trafia do `AccessLog` (system, kanał rest/soap, adres klienta, żądanie, status), a `GET /api/systems/{slug}/activity` łączy je z logami kanałów tego systemu (EventLog, QueueMessage) w jedną listę od najnowszego.

## 0.2.0
- SOAP ma zawsze odpowiedź w kopercie XML: zła koperta, walidacja i błędy dają `soap:Fault` (400/500 `text/xml`, nie JSON/500), a reguła negatywna z własnym ciałem i statusem 2xx daje kopertę sukcesu z tym ciałem (D19).

## 0.1.0
- Dyspozytor z pełnym łańcuchem decyzyjnym, DSL predykatów, binding szablonów i log wywołań.
