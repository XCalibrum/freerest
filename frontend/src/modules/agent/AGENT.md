# F17 — agent

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.3.0 · **Źródło:** nowy (D42)

## (a) Cel
Czat, w którym agent AI wykonuje prośby użytkownika na freereście, i karta jego ustawień.

## (b) Kontrakt
- **provides:** `AgentPage` (`/agent/:id?`), `AgentSettingsCard` (Ustawienia, wstawia ją `App`).
- **requires:** F02. **api_requires:** R24 (`/api/agent/**`).

## (c) Jak działa
1. `data.ts`: `useConversation` trzyma rozmowę i odpowiedź na żywo. Strumień SSE (`snapshot`, `delta`, `block`, `done`) jest otwarty tylko podczas odpowiedzi, po `done` rozmowa wczytuje się od nowa.
2. Rozmowa powstaje z pierwszą wiadomością albo plikiem. Niewysłane pliki trzyma serwer (`pending`).
3. `markdown.tsx`: własny renderer do elementów React, bez HTML z treści. Odnośnik `/...` to przejście w aplikacji, `http(s)` nowa karta, inne schematy są tekstem.
4. `messages-view.tsx`: działania pod rząd w jednej grupie, dłuższa niż 3 zwija się po zakończeniu.
5. Historia rozmów: panel po prawej, zwijany (ciasteczko `agent.history`); na wąskim ekranie nakładka.
6. `settings-card.tsx`: zapis po wyjściu z pola. Klucz API nie wraca z serwera, widać tylko, że jest.
7. `model-choice.tsx`: lista modeli i poziomów z `/api/agent/models`, nazwę spoza listy można wpisać. Wybór idzie z wiadomością i zostaje przy rozmowie.

## (d) Granice
- Ścieżek programów nie ustawia się w UI (`FREEREST_AGENT_*` na serwerze).

## (e) Testy
- [x] `index.test.tsx`: wysłanie, strumień, zatrzymanie, pliki, agent wyłączony, ustawienia. `markdown.test.tsx`.
