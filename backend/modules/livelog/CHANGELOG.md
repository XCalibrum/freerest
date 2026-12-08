# CHANGELOG — livelog

## 0.2.0
- Zdarzenia brokerów w strumieniu (`kind: "log"`: poziom, komunikat, klient, kanał, szczegóły): handler `logging` na
  loggerach `freerest.kafka`, `freerest.amqp`, `freerest.queues` (`install()`); osobne bufory: komunikaty 500,
  zdarzenia 1000, DEBUG 500 — rutyna protokołu nie wypycha ważnych wpisów.

## 0.1.0
- Strumień na żywo publikacji na tematy i kolejki: bufor 500 wpisów, migawka, SSE z `Last-Event-ID`, czyszczenie.
