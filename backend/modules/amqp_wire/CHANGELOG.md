# CHANGELOG — amqp_wire

## 0.2.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 0.2.0
- `start_amqp(..., retry_for)` ponawia bind co 0,5 s (po `--reload` stary worker chwilę trzyma :5672).
- Log brokera (`trace.py`, `app.core.brokerlog`): połączenie (nazwa, użytkownik, vhost), odmowa logowania, brak
  heartbeatu, rozłączenie, metody kanału (declare/bind/consume/cancel/nack/reject jako INFO, reszta DEBUG), błędy
  kanału, brak trasy, odrzucona publikacja, `basic.deliver` (DEBUG).
- `_cleanup` czeka na anulowane pętle połączenia — przerwana w pół zapytania trzymała połączenie z bazą.

## 0.1.0
- Faza 3 (D29): freerest słucha AMQP 0-9-1 (domyślnie :5672, login guest/guest) na stanie `queues` —
  deklaracje, bindingi, publikacja z właściwościami, konsumenci z prefetch, ack/nack/reject → DLX z `x-death`,
  potwierdzenia wydawcy, `mandatory` → `basic.return`, kolejki exclusive/auto-delete. Testy na aio-pika i pika.
