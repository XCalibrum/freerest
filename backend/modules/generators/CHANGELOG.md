# CHANGELOG — generators

## 0.3.0
- Źródło `records` przyjmuje `record_ids`: wysyłane są tylko wybrane rekordy, po kolei i w kółko; nieznane id → 400 przy starcie.
- Pola typu `json` zapisane jako tekst idą w komunikacie jako obiekty JSON.

## 0.2.0
- Źródło `records` przyjmuje `expand` (np. `client,items.product`): rekordy w komunikatach niosą relacje; nieznana relacja → 400 przy starcie.

## 0.1.0
- W4: generator eventów i komunikatów (single/series/stream/burst), źródło szablon albo rekordy obiektu, postęp i stop.
