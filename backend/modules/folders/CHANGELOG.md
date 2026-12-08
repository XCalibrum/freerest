# CHANGELOG — folders

## 0.4.0
- Rodzaj foldera `connector` (łączniki R20, D30). Usunięcie foldera zdejmuje go także z łączników.

## 0.3.0
- Zmiana kontraktu: foldery tylko dla systemów i obiektów. `KINDS` = (`system`, `object`); migracja startowa kasuje foldery rodzaju `topic`/`queue`.

## 0.2.0
- Hierarchia: pole `parent` (slug foldera tego samego rodzaju, pusty = katalog główny); rodzic musi istnieć, pętle odrzucane.
- Usunięcie foldera przenosi jego podfoldery na poziom wyżej (`parent` staje się pusty).

## 0.1.0
- Foldery grupujące zasoby tego samego rodzaju (`system`, `object`, `topic`, `queue`) z kolorem z palety.
- Usunięcie foldera zdejmuje go z zasobów, które go wskazywały.
