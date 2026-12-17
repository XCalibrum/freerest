# CHANGELOG — events

## 1.1.2
- Wiersz rekordu tematu: „klucz” i „wstrzymany” tłumaczone w UI EN.

## 1.1.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 1.2.0
- Ekran tematu: przycisk „Usuń temat” w nagłówku (backend kaskadowo usuwa też DLT); zdjęta zbędna plakietka kanału „kafka”.

## 1.1.0
- Ekran tematu: jedna kolumna zwijanych sekcji; ustawienia i konfiguracja na górze, potem stan, ręczna publikacja/wysyłka, generator, konsumenci, log.

## 1.0.0
- W7: publikacja z kluczem i nagłówkami, log z partycją/offsetem, karta konfiguracji tematu (partycje, RF, retencja, cleanup.policy, max.message.bytes, schemat, DLT/retry), grupy konsumentów z lagiem i resetem, DLT z replay, purge, stan kanału i symulacja odrzuceń.

## 0.6.0
- Zmiana kontraktu: foldery tylko dla systemów i obiektów. Ekran tematu bez wyboru foldera.

## 0.5.0
- Bez zakładki „Eventy”: ekran tematu pod systemem (`/systemy/:sysSlug/eventy/:topicSlug`); dodawanie kanału odbywa się w ekranie systemu.

## 0.4.0
- W szczegółach tematu nazwa zapisuje się w miejscu, a ścieżka (`Crumbs`) prowadzi z powrotem do listy i do systemu-dawcy.

## 0.3.0
- Wykaz tematów w grupach systemu, który je udostępnia (nagłówek grupy prowadzi do ekranu systemu), grupa „Bez systemu”.
- Wybór dawcy kanału w oknie dodania i w kartach szczegółów (`SystemPicker` z F04).
- Własny test widoku (`index.test.tsx`).

## 0.2.0
- Foldery tematów (pasek nad wykazem, wybór w oknie), plakietka kanału Kafka na kafelku, klucz partycji w szczegółach.

## 0.1.0
- Kafelki tematów, log zdarzeń i ręczna publikacja.
