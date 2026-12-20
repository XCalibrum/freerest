# CHANGELOG — connectors (frontend)

## 1.7.0 (2026-12-20)
- Karta „Safer” na ekranie łącznika: włącznik, odstęp ponowień i liczba prób, lista odłożonych komunikatów (czekające i wymagające uwagi)
  z „Ponów teraz” i „Usuń”.

## 1.6.0 (2026-12-13)
- Opis operacji w edytorze i pod nazwą na tablicy.

## 1.5.0 (2026-12-08)
- Lista łączników: „Importuj łącznik” (plik z „Eksportuj” albo wklejony JSON), ostrzeżenia o brakujących poświadczeniach.

## 1.4.0 (2026-12-08)
- Cała tablica łącznika („Wystawiasz” i „Systemy docelowe” z liniami) siedzi w zwijanej karcie „Połączenia”
  z licznikiem połączeń; stan zwinięcia pamiętany osobno dla każdego łącznika.
- Edytor operacji: sekcje „Operacja”, „Przykłady” i błędy operacji są zwijane (chevron + `aria-expanded`),
  stan zwinięcia pamiętany ciasteczkiem osobno dla każdej operacji.

## 1.3.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 1.3.0 (2026-12-08)
- Ekran łącznika ma kartę „Serwer MCP” (F16).

## 1.2.0 (2026-12-07)
- Systemy docelowe na tablicy: każda pozycja to zwijana karta (chevron + `aria-expanded`, stan w ciasteczku, `id` jako kotwica),
  nagłówek to jednostringowe podsumowanie (nazwa, licznik usług, adres · poświadczenie).
- Linie SVG nie znikają przy zwinięciu karty systemu: 1-pikselowe kotwice `target:<opId>` NA POCZĄTKU podsumowania nagłówka
  podtrzymują cele łączenia — linie zbiegają się w lewej krawędzi nagłówka zwiniętej karty; kotwice PO tekście wypychały
  linie poza kartę przy długim adresie bazowym („lecą w kosmos”).
- Edycja systemu (nazwa, adres bazowy, poświadczenie) przeniesiona do okna; przycisk „Edytuj system” w akcjach karty.
- Uchwyt przeciągania podświetla się (scale + ring) w trakcie chwytania, a cele zrzutu mają wyraźniejsze obramowanie w trakcie łączenia.

## 1.1.0 (2026-12-07)
- Systemy docelowe na tablicy, poświadczenie wybierane w oknie z wyszukiwaniem, lina za kursorem i podświetlenie celu.
- Ekran połączenia: zwijane sekcje, osobne karty żądania i odpowiedzi, edytor XSLT z podglądem.

## 1.0.0
- Łącznik v2: ekran z tablicą „Wystawiasz” | „System docelowy” (usługi z operacjami, poświadczenie i limit czasu po stronie C).
  Połączenie operacji B z operacją C przeciągnięciem uchwytu albo klik-klik, linie SVG (klik otwiera połączenie).
- Edytor operacji `/lacznik/:slug/operacja/:opId`: pola rodzaju, przykłady żądania/odpowiedzi (źródło pól mappingu), błędy operacji,
  pola maskowane, adres dla A, test operacji C.
- Ekran połączenia `/lacznik/:slug/polaczenie/:opId`: mapowanie żądania i odpowiedzi, błędy C → błędy B liniami (klik-klik/przeciąganie,
  ponowienia, mapowanie pól błędu), tester i przebiegi tej operacji.
- Usunięte karty schematów i polityki błędów; okno „Dodaj łącznik” tylko z nazwą i folderem.

## 0.3.2
- Lista łączników: bez nagłówka „Łącznik” powtarzającego pozycję menu (tytuł tylko przy otwartym folderze,
  jak lista systemów).

## 0.3.1
- Przycisk „Eksportuj” na ekranie łącznika: pojedynczy łącznik jako plik paczki (`GET /api/packages/connectors/{slug}/export`).

## 0.3.0
- Karta „Błędy systemu docelowego”: reguły polityki (D36) w kolejności (przeciąganie), okno reguły (rodzaj wyniku, status albo zakres,
  kod SOAP Fault, predykat na treści, retry, odpowiedź albo passthrough), link do mapowania błędu w edytorze F14, reguły domyślne
  z nadpisaniem statusu i kodu.
- Karta „Tester”: ciało, nagłówki i parametry ścieżki jak od A, wynik i oś kroków (wejście → żądanie do C → odpowiedź C → odpowiedź dla A).
- Karta „Przebiegi”: ostatnie przebiegi z rodzajem wyniku i czasem, klik otwiera kroki, filtr „Tylko błędy”.

## 0.2.0
- Lista łączników: kafelki z folderami (drag & drop jak systemy), na kafelku `B rodzaj → C rodzaj`, stan i ostatni przebieg,
  okno „Dodaj łącznik” (nazwa, klucz, rodzaj wejścia i celu z polem wymaganym, folder).
- Ekran łącznika `/lacznik/:slug`: włączony, duplikuj, usuń, karty Wystawienie (B) z adresem kontraktu do skopiowania,
  System docelowy (C) z poświadczeniem, limitem czasu i „Test połączenia”, Schematy (definicja, endpoint, obiekt, próbka) i Mapowania.
  Pola zapisują się po zmianie (PATCH), błąd walidacji widać przy karcie.

## 0.1.0
- Zakładka Łącznik (`/lacznik`): pusty stan listy łączników i zakładki Łączniki / Poświadczenia.
