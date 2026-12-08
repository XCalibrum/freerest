# F05 — packages

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.4.0 · **Źródło:** nowy

## (a) Cel
Galeria paczek startowych, podgląd zawartości paczki, instalacja, import z JSON i kopiowanie JSON.

## (b) Kontrakt
- **provides:** `PackagesListPage`, `PackageDetailPage`, typy `Seed`, `PackageBody`.
- **requires:** F01, F02, R10 (`/api/packages/**`).

## (c) Jak działa
1. Kafelki paczek startowych (nazwa i opis), bez nagłówka listy (menu boczne pokazuje pozycję), import JSON w oknie (przycisk nad wykazem).
2. Szczegóły paczki (`/paczki/:slug`, w ścieżce Paczki → nazwa paczki): surowy JSON paczki, przycisk „Zainstaluj”, plomba „Zainstalowano” z godziną przy ponownym wejściu i „Kopiuj JSON”.
3. Instalacja podmienia system o tym samym kluczu i przenosi na ekran tego systemu.

## (d) Granice
- Import tylko z wklejonego JSON (bez wybierania pliku z dysku).

## (e) Testy
- [x] `src/modules/packages/index.test.tsx`: galeria paczek z API (plomba instalacji z danych API).

## (f) Referencje
- Plan realizacji: Faza 4, D5, D16 (plomba instalacji)
