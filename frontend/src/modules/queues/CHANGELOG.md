# CHANGELOG — queues

## 1.1.2
- Liczniki konsumenta („dostarczone”, „niepotwierdzone”) tłumaczone w UI EN; przykład nagłówków w polach bez polskich wartości (`{"x-source": "demo"}`).

## 1.1.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 1.2.0
- Karta „Bindingi": iconka (i) z wyjaśnieniem parametrów (exchange, typ exchange, klucz routingu, argumenty nagłówków) po polsku i angielsku — tak samo jak przy konfiguracji kolejki i tematu.

## 1.1.0
- Ekran kolejki: jedna kolumna zwijanych sekcji; ustawienia i konfiguracja na górze, potem stan, ręczna publikacja/wysyłka, generator, konsumenci, log.

## 1.0.0
- Refaktor bez zmiany zachowania: `send-card.tsx` (wysyłka z właściwościami AMQP) wydzielony z index.tsx.
- W7: wysyłka z nagłówkami i właściwościami AMQP, log ze stanem i x-death, konfiguracja kolejki (durable/exclusive/auto-delete, argumenty x-*), Utwórz DLQ, bindingi z exchange (direct/topic/fanout/headers), konsumenci i liczniki, DLQ z replay, purge, stan i symulacja odrzuceń.

## 0.6.0
- Zmiana kontraktu: foldery tylko dla systemów i obiektów. Ekran kolejki bez wyboru foldera.

## 0.5.0
- Bez zakładki „Kolejki”: ekran kolejki pod systemem (`/systemy/:sysSlug/kolejki/:queueSlug`); dodawanie kanału odbywa się w ekranie systemu.

## 0.4.0
- Szczegóły kolejki mają ścieżkę (`Crumbs`): Kolejki → system-dawca → kolejka; opis zapisuje się w miejscu obok nazwy.

## 0.2.0
- Foldery kolejek (pasek nad wykazem, wybór w oknie), plakietka kanału Rabbit na kafelku.

## 0.1.0
- Lista kolejek, ustawienia kolejki, ręczne wysłanie wiadomości i log wiadomości.
