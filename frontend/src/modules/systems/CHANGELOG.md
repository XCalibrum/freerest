# CHANGELOG — systems

## 0.20.2
- Tester: etykieta pola parametru ścieżki w języku interfejsu („Parameter id” po angielsku).

## 0.20.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 0.20.0
- Ekran systemu ma kartę „Serwer MCP” (F16).

## 0.19.0
- Edytor endpointu: w metodach jest `QUERY` (OpenAPI 3.2 — bezpieczne żądanie z ciałem) obok GET/POST/PUT/PATCH/DELETE.

## 0.18.0
- Karta „Kto się łączy” ma pagination: początkowo 10 najnowszych wierszy + przycisk „Pokaż więcej” (następne 10, `limit`/`offset` w API). Auto-odświeżanie (co 5 s) utrzymuje rozmiar okna widocznych wierszy, a lista nie rośnie w nieskończoność.

## 0.17.0
- „Kto się łączy” odświeża się samo co 5 s (gdy karta przeglądarki jest widoczna), bez przycisku „Odśwież”.
- Ekran systemu: „+” przy sekcjach REST, SOAP, Tematy (Kafka) i Kolejki (RabbitMQ) zamiast przycisków „Dodaj usługę” i „Dodaj kanał” w nagłówku. Usunięty pasek „boxów” (`ContractSummary`), który prowadził na pustą trasę (`#rest` w HashRouter).
- Eksport systemu do pliku JSON paczki z nazwą i opisem (okno „Eksportuj”).
- Wykaz systemów: na kafelku podsumowanie (REST, SOAP, tematy, kolejki).
- Edytor endpointu: odpowiedź SOAP edytowana jako XML (konwersja `fieldsToXml`/`xmlToFields`), karta „Odpowiedzi negatywne” (reguły warunek → status, kod, komunikat, własne ciało) zamiast JSON w widoku zaawansowanym.
- „Stan działania”: treść błędu w polu wielowierszowym, tryb „błędny request”, własne ciało odpowiedzi. Usługa REST: pole „Format odpowiedzi błędu”. Opóźnienie z podpowiedzią jednostek.

## 0.16.0
- Kontrakt systemu przy endpoincie pokazuje wysyłkę zwrotną („webhook JSON” albo „webhook SOAP”) obok tematu i kolejki.

## 0.15.0
- Ekran systemu: pole „Nazwa API" w karcie Konfiguracja (obok nazwy) pozwala zmienić klucz w adresach; po zapisie ekran wchodzi pod `/systemy/{nowy}` i wszystkie adresy mocków idą za nim.

## 0.14.0
- Ekran systemu: konfiguracja (nazwa, opis) na górze, bez folderu i bez powtórzenia nazwy/opisu w nagłówku; bez przypisu pod kontraktem.
- Sekcje REST/SOAP/Kafka/RabbitMQ, Dane i Kto się łączy jako zwijane karty (stan zapamiętany w przeglądarce).
- Broker bez konfiguracji opisany jako wbudowany we freerest (bez instrukcji zmiennych środowiskowych).
- Dane (obiekty): `objects-card.tsx` — przycisk „Przypnij obiekt” w karcie, lista i okno wyboru stronicowane i szukane po stronie serwera.

## 0.13.0
- Refaktor bez zmiany zachowania: `list-page.tsx` (SystemsListPage) wydzielony z index.tsx.
- Nowy ekran systemu: kontrakt „Co wystawia freerest” po protokołach (REST/SOAP/Kafka/RabbitMQ) z pełnymi adresami do skopiowania, kluczem, publikacjami, stanem awarii i pochodzeniem; jedna kolumna zamiast dwóch. SystemDetailPage wydzielony do system-page.tsx, komponenty kontraktu w exposure.tsx.

## 0.12.0
- W5: karta „Stan działania” (`FaultCard`) na ekranie usługi i endpointu zamiast przełącznika „działa niepoprawnie”; tryby z opisem i domyślnymi odpowiedziami, działa także dla zasobów tylko do podglądu.

## 0.11.0
- Lista systemów bez nagłówka „Systemy” (menu boczne pokazuje pozycję); nagłówkiem jest tylko nazwa otwartego foldera.

## 0.10.0
- Karta „Kto się łączy” na ekranie systemu: lista ostatnich wejść z `GET /api/systems/{slug}/activity` (adres klienta, żądanie REST/SOAP albo publikacja na kanał, status, czas) z przyciskiem „Odśwież”.

## 0.9.0
- M2M (D22): ekran systemu ma po lewej kartę „Obiekty tego systemu” (wiersze z kliknięciem prowadzą do `/obiekty/:key`) i przycisk „Dodaj obiekt” — okno z wyborem (`ChipsSelect`) spośród obiektów jeszcze nieprzypiętych, zapis `POST /api/systems/{slug}/objects`; odpięcie pary z poziomu chipa na ekranie obiektu.
- `SystemPicker` usunięty (wybór systemu w formularzu obiektu stracił sens); `useSystems` zostaje (wykaz systemów).
- Trasy per-system dla obiektów (`/systemy/:sysSlug/obiekty/...`) usunięte z `App.tsx` — obiekt tworzy się tylko globalnie.

## 0.8.0
- Wykaz systemów jak przeglądarka plików: foldery to kafelki obok systemów (klik otwiera), w środku foldera widać jego zasoby i kafelkę „poziom wyżej”; zasoby bez foldera tylko w katalogu głównym.
- Przeciągnięcie kafelki systemu na kafelkę foldera przypina folder (`PUT /api/systems/{slug}`), upuszczenie na „poziom wyżej” zdejmuje albo przenosi wyżej.

## 0.7.0
- Ekran systemu: przycisk „Dodaj kanał” otwiera okno (nazwa + rodzaj Kafka/Rabbit) i tworzy temat/kolejkę przypisaną do tego systemu; wpisy kanałów prowadzą do `/systemy/:sysSlug/eventy/:slug` i `/systemy/:sysSlug/kolejki/:slug`.
- Tester dla usługi SOAP: pole koperty XML zamiast ścieżki i metody, żądanie z `content-type: text/xml`, surowy XML odpowiedzi wyświetlany bez formatowania JSON.
- Edytor endpointu SOAP: bez wyboru metody i ścieżki, pola „Operacja” i opis koperty.

## 0.6.0
- Tester wybiera pierwszy endpoint również wtedy, gdy lista endpointów doczytała się już po starcie ekranu (dawniej `selected` był ustawiany raz, na pustej liście, więc tester nigdy nic nie wysyłał).
- Test przeklikowy całej aplikacji: `src/app.test.tsx` (system → usługa → endpoint → zapis → wywołanie mocka).

## 0.5.0
- Ekran systemu: nazwa, opis i folder zapisują się w miejscu (karta „Konfiguracja”), usunięcie systemu przez `ConfirmDialog`.
- Edytor endpointu jest osobnym podwidokiem pod trasą `/systemy/:sysSlug/uslugi/:svcSlug/endpointy/:epId`, dane pobiera `GET /api/endpoints/{id}`.
- Nad każdym ekranem ścieżka (`Crumbs`) zamiast linku „Wróć”.

## 0.4.0
- Ekran systemu pokazuje kanały przypisane do systemu (karta „Kanały tego systemu”, klik wiersza prowadzi do tematu albo kolejki).
- `useSystems` i `SystemPicker` współdzielone z `events` i `queues`; typy `ChannelDef` i `Access` z polami `publish_topic`/`publish_queue`.

## 0.2.0
- Foldery systemów (pasek nad wykazem, wybór w oknie tworzenia), kafelek z opisem i odcieniem.
- Ekran systemu zbiera dane po kluczu systemu: „Dostęp do systemu” z pełnymi adresami endpointów i tematami oraz kolejkami.

## 0.1.0
- Ekrany systemów/usług/endpointów, katalog bindingów i tester.
