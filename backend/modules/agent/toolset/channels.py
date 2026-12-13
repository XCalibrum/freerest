"""Narzędzia: tematy (Kafka), kolejki i exchange (RabbitMQ), generator komunikatów."""

from functools import partial

from modules.agent.toolset.spec import AgentTool, api_tool, flag, items, num, obj, text

_t = partial(api_tool, "channels")
_TOPIC = text("Klucz tematu.")
_QUEUE = text("Klucz kolejki.")
_EXCHANGE = text("Nazwa exchange.")
_PAYLOAD = obj("Treść komunikatu.")
_HEADERS = obj("Nagłówki komunikatu.")
_PAGE = {"limit": num(), "offset": num()}
_IDS = items(text(), "Id komunikatów. Puste = wszystkie.")
_QUEUE_FIELDS = {
    "name": text(),
    "description": text(),
    "system": text("Klucz systemu, do którego należy kolejka."),
    "exchange": text("Exchange, z którym ją powiązać. Pusty = domyślny."),
    "routing_key": text(),
    "durable": flag(),
    "exclusive": flag(),
    "auto_delete": flag(),
    "arguments": obj("Argumenty x-* wg describe_format(channels)."),
}

TOOLS: list[AgentTool] = [
    _t("list_topics", "GET /api/topics", "Tematy Kafki.", {"system": text("Tylko tego systemu.")}),
    _t(
        "get_topic", "GET /api/topics/{topic_slug}", "Temat z konfiguracją.", {"topic_slug": _TOPIC}
    ),
    _t(
        "create_topic",
        "POST /api/topics",
        "Tworzy temat Kafki.",
        {
            "slug": text("Klucz (nazwa tematu dla klientów)."),
            "name": text(),
            "system": text("Klucz systemu, do którego należy temat."),
            "config": obj("Konfiguracja wg describe_format(channels)."),
        },
        ("slug",),
    ),
    _t(
        "update_topic",
        "PUT /api/topics/{topic_slug}",
        "Zmienia nazwę albo system tematu.",
        {"topic_slug": _TOPIC, "name": text(), "system": text()},
    ),
    _t(
        "configure_topic",
        "PUT /api/topics/{topic_slug}/config",
        "Zmienia konfigurację tematu (tylko podane pola): partycje, retencja, DLT, retry, stan, odrzucenia.",
        {"topic_slug": _TOPIC, "config": obj("Pola wg describe_format(channels).")},
        ("config",),
        body="config",
    ),
    _t(
        "delete_topic",
        "DELETE /api/topics/{topic_slug}",
        "Usuwa temat z komunikatami.",
        {"topic_slug": _TOPIC},
    ),
    _t(
        "publish_event",
        "POST /api/topics/{topic_slug}/publish",
        "Publikuje komunikat na temat.",
        {
            "topic_slug": _TOPIC,
            "payload": _PAYLOAD,
            "key": text("Klucz (wybiera partycję)."),
            "headers": _HEADERS,
            "partition": num(),
        },
        ("payload",),
    ),
    _t(
        "list_topic_events",
        "GET /api/topics/{topic_slug}/events",
        "Komunikaty na temacie.",
        {"topic_slug": _TOPIC, **_PAGE},
    ),
    _t(
        "purge_topic",
        "DELETE /api/topics/{topic_slug}/events",
        "Usuwa wszystkie komunikaty z tematu.",
        {"topic_slug": _TOPIC},
    ),
    _t(
        "consume_topic",
        "GET /api/topics/{topic_slug}/consume",
        "Czyta jak konsument w grupie i zapisuje offsety.",
        {
            "topic_slug": _TOPIC,
            "group": text("Grupa konsumentów."),
            "max": num(),
            "reset": text("Skąd zaczyna nowa grupa.", "earliest", "latest"),
        },
        ("group",),
    ),
    _t(
        "nack_event",
        "POST /api/topics/{topic_slug}/nack",
        "Odrzuca komunikat: trafia na retry albo DLT.",
        {"topic_slug": _TOPIC, "partition": num(), "offset": num(), "reason": text()},
        ("partition", "offset"),
    ),
    _t(
        "list_consumer_groups",
        "GET /api/topics/{topic_slug}/groups",
        "Grupy konsumentów tematu z offsetami i lagiem.",
        {"topic_slug": _TOPIC},
    ),
    _t(
        "reset_consumer_group",
        "POST /api/topics/{topic_slug}/groups/{group}/reset",
        "Przestawia offsety grupy.",
        {
            "topic_slug": _TOPIC,
            "group": text(),
            "to": {"description": "earliest, latest albo numer offsetu."},
            "partition": num("Tylko ta partycja."),
        },
    ),
    _t(
        "replay_topic",
        "POST /api/topics/{topic_slug}/replay",
        "Publikuje ponownie komunikaty (z DLT wracają na temat źródłowy).",
        {"topic_slug": _TOPIC, "ids": _IDS},
    ),
    _t(
        "list_queues",
        "GET /api/queues",
        "Kolejki RabbitMQ z konfiguracją.",
        {"system": text("Tylko tego systemu.")},
    ),
    _t(
        "create_queue",
        "POST /api/queues",
        "Tworzy kolejkę RabbitMQ. Z exchange od razu zakłada powiązanie.",
        {
            "slug": text("Klucz (nazwa kolejki dla klientów)."),
            **_QUEUE_FIELDS,
            "queue_type": text("", "classic", "quorum"),
            "config": obj("Stan i symulacja odrzuceń: {state, reject}."),
        },
        ("slug",),
    ),
    _t(
        "update_queue",
        "PUT /api/queues/{queue_id}",
        "Zmienia kolejkę.",
        {"queue_id": text("Id albo klucz kolejki."), **_QUEUE_FIELDS},
    ),
    _t(
        "configure_queue",
        "PUT /api/queues/{queue_id}/config",
        "Stan kolejki, odrzucenia i argumenty, także na wygenerowanej z obiektu.",
        {
            "queue_id": text("Id albo klucz kolejki."),
            "state": text("", "ok", "paused", "unavailable"),
            "reject": obj("{percent: 0..100, when: warunek albo null}"),
            "arguments": obj("Argumenty x-*."),
            "durable": flag(),
            "exclusive": flag(),
            "auto_delete": flag(),
        },
    ),
    _t(
        "create_dead_letter_queue",
        "POST /api/queues/{queue_id}/dlq",
        "Dokłada kolejce DLQ z exchange dead-letter.",
        {"queue_id": text("Id albo klucz kolejki.")},
    ),
    _t(
        "delete_queue",
        "DELETE /api/queues/{queue_id}",
        "Usuwa kolejkę z komunikatami.",
        {"queue_id": text("Id albo klucz kolejki.")},
    ),
    _t(
        "list_queue_bindings",
        "GET /api/queues/{queue_slug}/bindings",
        "Powiązania kolejki z exchange.",
        {"queue_slug": _QUEUE},
    ),
    _t(
        "publish_message",
        "POST /api/queues/{queue_slug}/messages",
        "Wysyła komunikat wprost do kolejki.",
        {
            "queue_slug": _QUEUE,
            "payload": _PAYLOAD,
            "headers": _HEADERS,
            "properties": obj("Właściwości AMQP, np. correlation_id, priority, expiration."),
            "routing_key": text(),
        },
        ("payload",),
    ),
    _t(
        "list_queue_messages",
        "GET /api/queues/{queue_slug}/messages",
        "Komunikaty w kolejce bez ich pobierania.",
        {"queue_slug": _QUEUE, **_PAGE},
    ),
    _t(
        "purge_queue",
        "DELETE /api/queues/{queue_slug}/messages",
        "Czyści kolejkę.",
        {"queue_slug": _QUEUE},
    ),
    _t(
        "consume_queue",
        "POST /api/queues/{queue_slug}/consume",
        "Pobiera komunikaty jak konsument. Bez auto_ack trzeba je potwierdzić.",
        {
            "queue_slug": _QUEUE,
            "count": num(),
            "consumer": text("Nazwa konsumenta."),
            "auto_ack": flag(),
            "prefetch": num(),
        },
    ),
    _t(
        "ack_message",
        "POST /api/queues/{queue_slug}/messages/{message_id}/ack",
        "Potwierdza komunikat.",
        {"queue_slug": _QUEUE, "message_id": text()},
    ),
    _t(
        "nack_message",
        "POST /api/queues/{queue_slug}/messages/{message_id}/nack",
        "Odrzuca komunikat: requeue=true zwraca do kolejki, false wysyła do DLQ.",
        {"queue_slug": _QUEUE, "message_id": text(), "requeue": flag()},
    ),
    _t(
        "get_queue_stats",
        "GET /api/queues/{queue_slug}/stats",
        "Liczniki komunikatów i konsumenci kolejki.",
        {"queue_slug": _QUEUE},
    ),
    _t(
        "replay_queue",
        "POST /api/queues/{queue_slug}/replay",
        "Wysyła ponownie komunikaty (z DLQ wracają do kolejki źródłowej).",
        {"queue_slug": _QUEUE, "ids": _IDS},
    ),
    _t("list_exchanges", "GET /api/exchanges", "Exchange RabbitMQ.", {"system": text()}),
    _t(
        "create_exchange",
        "POST /api/exchanges",
        "Tworzy exchange.",
        {
            "name": _EXCHANGE,
            "type": text("", "direct", "topic", "fanout", "headers"),
            "system": text(),
            "durable": flag(),
            "auto_delete": flag(),
        },
        ("name", "type"),
    ),
    _t(
        "delete_exchange",
        "DELETE /api/exchanges/{name}",
        "Usuwa exchange z powiązaniami.",
        {"name": _EXCHANGE},
    ),
    _t(
        "list_exchange_bindings",
        "GET /api/exchanges/{name}/bindings",
        "Powiązania exchange.",
        {"name": _EXCHANGE},
    ),
    _t(
        "create_binding",
        "POST /api/exchanges/{name}/bindings",
        "Wiąże kolejkę z exchange.",
        {
            "name": _EXCHANGE,
            "queue": _QUEUE,
            "routing_key": text("Dla topic z * i #."),
            "arguments": obj("Dla headers: nagłówki i x-match."),
        },
        ("queue",),
    ),
    _t(
        "delete_binding",
        "DELETE /api/exchanges/bindings/{binding_id}",
        "Usuwa powiązanie.",
        {"binding_id": text()},
    ),
    _t(
        "publish_to_exchange",
        "POST /api/exchanges/{name}/publish",
        "Publikuje przez exchange i zwraca kolejki, do których trafił komunikat.",
        {
            "name": _EXCHANGE,
            "routing_key": text(),
            "payload": _PAYLOAD,
            "headers": _HEADERS,
            "properties": obj(),
        },
        ("payload",),
    ),
    _t(
        "list_generator_runs",
        "GET /api/generators",
        "Przebiegi generatora z postępem.",
        {"target": text("Klucz tematu albo kolejki.")},
    ),
    _t(
        "start_generator",
        "POST /api/generators",
        "Uruchamia generator komunikatów. Opis pól: describe_format(channels).",
        {
            "scenario": text("", "single", "series", "stream", "burst"),
            "target_kind": text("", "topic", "queue"),
            "target": text("Klucz tematu albo kolejki."),
            "source": text("", "template", "records"),
            "template": {
                "description": "Szablon komunikatu z {{seq}}, {{now}}, {{uuid}}, {{record.pole}}."
            },
            "object": text("Dla records: klucz obiektu."),
            "record_ids": items(text()),
            "expand": items(text()),
            "count": num("Liczba komunikatów. 0 w stream = bez końca."),
            "interval_ms": num(),
            "burst_size": num(),
            "key": text("Klucz komunikatu na temacie (szablon)."),
            "headers": obj(),
        },
        ("scenario", "target_kind", "target"),
    ),
    _t(
        "get_generator_run",
        "GET /api/generators/{run_id}",
        "Postęp przebiegu generatora.",
        {"run_id": text()},
    ),
    _t(
        "stop_generator",
        "POST /api/generators/{run_id}/stop",
        "Zatrzymuje generator.",
        {"run_id": text()},
    ),
]
