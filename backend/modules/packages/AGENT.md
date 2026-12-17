# R10 — packages

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.14.0 · **Źródło:** nowy

## (a) Cel
Paczki instalacyjne: format JSON (system + usługi + endpointy + obiekty + tematy + kolejki + rekordy), seeds i import/eksport.

## (b) Kontrakt
- **provides:** `apply_package`, `export_package`, `list_seeds`, `read_seed`, API `/api/packages/**`.
- **requires:** R05, R06, R11 (tematy), R12 (kolejki) — encje tworzone przez ich publiczne API.

## (c) Jak działa
1. Instalacja podmienia system o tym samym slug (usuwa i tworzy od nowa), obiekty, tematy i kolejki istniejące pomija.
2. Temat albo kolejkę z paczki zapisuje się z `system = slug paczki`, więc kanał nadal należy do tego systemu; przy przeinstalowaniu paczki istniejącemu kanałowi tylko potwierdza się dawcę.
3. Wpisy `topics`/`queues` w paczce mogą być zwykłym kluczem (string) albo obiektem (`slug`, `name`, `folder`, a dla kolejki także `exchange`, `routing_key`, `durable`).
4. Rekordy seedów są idempotentne (unikat `value_taken` pomijany).
5. Seeds: `klienty`, `karty`, `aml`, `kyc` w `seeds/*.json`.
6. Eksport zbiera tematy i kolejki przypisane do systemu (`list_topics`/`list_queues` po slugu), więc paczka odtwarza też własność kanałów.
7. W paczce są też obiekty, do których odwołują się zachowania endpointów (`behavior.object`), razem z polami i folderami; bez nich odtworzony mock nie zapisałby rekordu.
8. Import z mapą `rename_channels` (`{stara: nowa}`, pole poza formatem paczki, zdejmowane przed instalacją) przepisuje nazwy kanałów w całej paczce (`channels.py`): definicje tematów, kolejek i exchange, `dead_letter_of`, bindingi, argumenty `x-dead-letter-*`, klucze `topic`/`queue`/`exchange`/`routing_key` w specyfikacjach endpointów i łącznikach. DLQ/DLX dostają nazwę od kolejki głównej. Nowe nazwy muszą być wolne (409 `packages.channel_taken`, nic nie powstaje).

## (d) Granice
- Paczki nie łączą się technicznie: powiązanie tylko przez tekstowe id klienta.

## (e) Kryteria akceptacji i testy
- [x] instalacja seedów i pełne przepływy klientów/kart/AML
- [x] wiadomość z endpointu trafia też do kolejki (`spec.publish.queue`)
- [x] po instalacji kanał ma `system` equalny slugowi paczki
- [x] kopia pod nowym kluczem z `rename_channels` ma własne kanały (z DLQ), oryginał bez zmian; zajęta nazwa → 409 bez zmian w bazie
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/packages`

## (f) Referencje
- Plan realizacji: Faza 4, D5, D13, D17

