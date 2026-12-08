# F07 — queues

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 1.0.0 · **Źródło:** nowy

## (a) Cel
Ekran kolejki Rabbit jako kanału systemu: ustawienia, ręczne wysłanie wiadomości i log wiadomości.

## (b) Kontrakt
- **provides:** `QueueDetailPage`, typy `QueueItem`, `QueueMessageItem`.
- **requires:** F01 (`AdvancedOnly`), F02 (kontrolki), F04 (typ `SystemDef`), R12 (`/api/queues/**`).

## (c) Jak działa
1. Kanały nie mają własnej zakładki: kolejkę tworzy się i edytuje w ekranie systemu (karta „Kanały tego systemu”), a jej ekran wisi pod systemem.
2. Szczegóły (`/systemy/:sysSlug/kolejki/:queueSlug`): wysyłka z nagłówkami i właściwościami AMQP, generator (F10), liczniki gotowe/niepotwierdzone/wstrzymane/martwe i konsumenci, stan i symulacja odrzuceń (F11), konfiguracja kolejki z argumentami `x-*` i „Utwórz DLQ” (`broker-card.tsx`), bindingi (exchange tworzony, jeśli go nie ma), log ze stanem i `x-death`. Kolejka DLQ: „Ponów” pojedynczo i hurtem.
3. Log wiadomości pokazuje payload i źródło (endpoint mocka albo UI).

## (d) Granice
- Widok tylko produkcyjny: podgląd wiadomości, bez konsumpcji i podglądu kolejki w Rabbicie.

## (e) Testy
- [x] `src/modules/queues/index.test.tsx`: kolejka pod systemem w ścieżce, wysłanie komunikatu do logu.

## (f) Referencje
- Plan realizacji: Faza 5b, D13, D17, D18
