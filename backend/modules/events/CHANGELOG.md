# CHANGELOG — events

## 1.5.1
- Teksty widoczne dla użytkownika bez nazw produktów: zamiast nich „tematy” i „kolejki”, zamiast „broker” — „serwer”.

## 1.5.0
- Log tematu stronicowany: `GET /api/topics/{slug}/events?limit=&offset=` i licznik `GET …/events/count` → `{total}`.
- `add_live_groups(source)`: źródło aktywnych grup tematu (broker Kafki). `groups` łączy je z zatwierdzonymi offsetami —
  grupa podłączona bez commitu jest na liście (`state`, `members`, `committed`/`lag` = null), `reset_group` zakłada jej offsety.

## 1.4.0
- Słuchacze publikacji: `add_publish_listener(callback)` wołany po zapisaniu rekordu (`publish_event`, także z kafka_wire,
  replay i DLT), w tle (`app.core.listeners.PublishHub`), błąd słuchacza nie psuje publikacji. Używają łączniki (R20).

## 1.3.0
- `rename_topic_system`: gdy system zmienia nazwę API, tematy które go wskazywały (także DLT/retry) przechodzą na nowy klucz.

## 1.2.0
- Usunięty `KafkaEventPublisher` (tryb zewnętrznej Kafki) — freerest sam jest brokerem (`kafka_wire`, D29). Nowe `on_group_reset`.

## 1.1.0
- Nazwa tematu: poprawna nazwa Kafki (user.signedup) zostaje, zapis ludzki → slug (channel_name).

## 1.0.0
- W7: Kafka jak prawdziwy broker — konfiguracja tematu (partycje, RF, retencja, cleanup.policy, max.message.bytes, schemat), klucz/nagłówki, partycjoner murmur2, offsety, grupy konsumentów z lagiem i resetem, DLT/retry z nagłówkami, replay, purge, stan ok/paused/unavailable, deklaracja na Kafce.

## 0.6.0
- Zmiana kontraktu: foldery tylko dla systemów i obiektów. `TopicDef` bez pola `folder` (kolumnę usuwa migracja, pole w starych paczkach ignorowane).

## 0.5.0
- Publikacja przez API zapisuje jako źródło `source` z ciała żądania, a gdy brak — adres klienta (W1: widomo, kto opublikował).
## 0.4.0
- Temat należy do systemu: pole `system` (slug dawcy kanału), `list_topics(session, system)` i filtr `?system=` w API, `unassign_topic_system` przy usunięciu systemu.
- `get_topic` do odczytu po kluczu, `public()` zwraca `system`.

## 0.3.0
- Plakieta kanału w odpowiedzi (`channel: "kafka"`) i pole `folder` tematu, `update_topic` po slugu.

## 0.2.0
- Producent Kafka (`KafkaEventPublisher` na aiokafka) i `set_publisher` do podmiany portu w `app/wiring.py`.


## 0.1.0
- Tematy i log eventów, port publikacji z realizacją pamięciową.
