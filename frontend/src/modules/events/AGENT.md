# F06 — events

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 1.0.0 · **Źródło:** nowy

## (a) Cel
Ekran tematu eventów jako kanału systemu, ręczna publikacja i log zdarzeń.

## (b) Kontrakt
- **provides:** `EventDetailPage`, typ `Topic`.
- **requires:** F01, F02, F09 (foldery), F04 (typ `SystemDef`).

## (c) Jak działa
1. Kanały nie mają własnej zakładki: temat tworzy się i edytuje w ekranie systemu (karta „Kanały tego systemu”), a jego ekran wisi pod systemem.
2. Szczegóły (`/systemy/:sysSlug/eventy/:topicSlug`): publikacja z kluczem i nagłówkami, generator (F10), log z partycją/offsetem/przyczyną DLT, grupy konsumentów z lagiem i resetem, stan kanału i symulacja odrzuceń (F11), konfiguracja tematu jak w Kafce (`config-card.tsx`). Temat DLT: link do źródłowego, „Ponów” pojedynczo i hurtem; „Wyczyść log” na każdym temacie.

## (d) Granice
- Nie konsumuje eventów w UI (konsumenci zewnętrzni przez `/api/topics/{t}/consume` albo Kafkę).
- Nie dotyczy listy tematów „na szynie” — lista jest tylko w obrębie systemu.

## (e) Testy
- [x] `src/modules/events/index.test.tsx`: temat pod systemem w ścieżce, publikacja payloadu do logu.

## (f) Referencje
- Plan realizacji: Faza 5, D17, D18

