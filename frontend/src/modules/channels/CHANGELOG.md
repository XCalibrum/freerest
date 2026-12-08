# CHANGELOG — channels (frontend)

## 0.3.0
- `BrokersCard` przyjmuje `extra` (dalsze wiersze listy); w Ustawieniach są tam serwery MCP.

## 0.2.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 0.2.0
- Lista Tematów/Kolejek: tabela w ramce (`Table framed`) — wiersze nie zlewają się z tłem strony.
- `BrokersCard` (Ustawienia): stan Kafki i RabbitMQ z przyciskiem „Uruchom ponownie brokery” (`POST /api/brokers/restart`); ten sam przycisk przy błędzie brokera w „Jak się podłączyć”.
- Lista Tematów/Kolejek (menu): wyszukiwarka i filtr systemów są zbyteczne bez treści — ukryte podczas
  ładowania i przy pustej liście; po filtrze bez trafień zamiast „Brak pozycji” komunikat
  „Nic nie pasuje do wyszukiwania.”.
- Zabrany nagłówek powtarzający nazwę sekcji („Tematy”/„Kolejki”) — menu już pokazuje bieżącą pozycję
  (spójnie z Systemami, Obiektami i Paczkami); `ChannelListPage` bez propa `title`.

## 0.1.0
- Stan kanału (W5), symulacja odrzuceń konsumenta (W7), pole JSON.
