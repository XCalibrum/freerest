# R07 — runtime

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.12.0 · **Źródło:** nowy

## (a) Cel
Dyspozytor żądań do mocków: kolejność awarii, auth literalny, walidacja, reguły, binding, publikacja eventów, log wywołań i zbiorcza aktywność systemu (kto się łączy).

## (b) Kontrakt
- **provides:** `handle_mock`, `CallLog`, `AccessLog`, router `/mock/**`, `/soap/**`, `GET /api/services/{id}/calls`, `GET /api/systems/{slug}/activity`.
- **requires:** R05 (magazyn rekordów), R06 (definicje), R11 (eventy), R12 (kolejki), core.

## (c) Jak działa
1. Kolejność: awaria usługi → zepsuta auth → dobór endpointu (konkretne segmenty > parametry) → delay → licznik/`every_nth` → auth endpointu → walidacja parametrów → negatywy → zachowanie → sukces.
2. Predykaty i szablony wg DSL (`interp`): `{{request.body.*}}`, `{{record.*}}`, `{{now}}`, `{{uuid}}`.
6. Relacje: `get`/`list` z `expand`/`expand_from_request`, `related` (sub-zasób relacji), `publish.expand` wzbogaca ładunek.
   Dobór endpointu: wygrywa dokładna liczba segmentów, potem więcej stałych segmentów. Złożony identyfikator, którego ostatnia wartość
   równa się nazwie relacji, zostanie odczytany jako sub-zasób relacji.
7. `create`/`update` przyjmują relacje w ciele (`write_nested`); po zmianie rekordu `aggregates.py` publikuje `{obiekt}.changed`
   dla rekordów nadrzędnych, których `publish_expand` niesie listę z tym rekordem. Rekord, którego własne zdarzenie już poszło, nie dostaje drugiego.
3. Log wywołań maskuje pola `masked` i nie wycieka w odpowiedzi.
5. `publish.webhook` (`webhook.py`): po sukcesie ten sam ładunek idzie POST-em na zewnętrzny adres (JSON albo koperta SOAP 1.1), wynik w `AccessLog` jako `webhook`. Błąd odbiorcy nie zmienia odpowiedzi mocka.
4. Przy każdym wejściu na mock powstaje wpis `AccessLog` (system, rodzaj kanału, adres klienta, żądanie, status); `GET /api/systems/{slug}/activity` łączy logi REST/SOAP z publikacjami na tematy i kolejki tego samego systemu (W1).

## (d) Granice
- Nie parsuje JWT, nie tworzy definicji.

## (e) Kryteria akceptacji i testy
- [x] auth 401, binding 201, unikat 409, co n-ty 429, SOAP envelope, log maskowany
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/runtime`

## (f) Referencje
- Plan realizacji: Faza 2, D8–D12
