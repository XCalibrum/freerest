# CHANGELOG — live (frontend)

## 0.3.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 0.3.0
- Treść zdarzeń brokerów (log diagnostyczny) tłumaczona na angielski, gdy UI jest EN (`tLogMessage` w `log-en.ts`);
  nieznane frazy zostają po polsku. Wyszukiwanie trafia też w przetłumaczony tekst.

## 0.2.0
- Zdarzenia brokerów w strumieniu: filtr rodzaju (wszystko / komunikaty / zdarzenia brokera), poziom (ostrzeżenie,
  błąd), klient, przełącznik „Szczegóły protokołu” (DEBUG), rozwinięcie ze szczegółami. Limit widoku 1000 wpisów.

## 0.1.0
- Ekran Na żywo: strumień SSE publikacji na tematy i kolejki, filtry, wstrzymanie, rozwinięcie wiersza.
