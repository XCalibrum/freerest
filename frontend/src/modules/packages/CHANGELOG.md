# CHANGELOG — packages

## 0.5.0
- „Wczytaj paczkę”: opcjonalny klucz systemu. Puste pole podmienia system o kluczu z paczki jak dotąd; nowy klucz
  instaluje kopię obok, bez zmiany istniejącego systemu.
- Przy nowym kluczu lista „Nowe nazwy kanałów” (tematy, kolejki, własne exchange) z propozycją do poprawienia;
  idzie do importu jako `rename_channels`, więc kanały oryginału zostają przy nim.
- Ostrzeżenie, gdy system o docelowym kluczu już istnieje: instalacja zastąpi go w całości.

## 0.4.0
- Wyszukiwanie paczek, wczytanie paczki z pliku `.json` (albo wklejenie), pobranie paczki jako pliku.

## 0.4.0
- Galeria paczek bez nagłówka „Paczki” (menu boczne pokazuje pozycję).

## 0.3.0
- Szczegóły paczki mają ścieżkę (`Crumbs`: Paczki → nazwa paczki) zamiast linku „Wróć”.

## 0.2.0
- Plomba „Zainstalowano” z godziną na kafelku i ekranie paczki (dane `installed`/`installed_at` z API).

## 0.1.0
- Galeria paczek startowych, podgląd JSON paczki, instalacja i import.
