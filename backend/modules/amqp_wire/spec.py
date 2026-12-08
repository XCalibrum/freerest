"""Specyfikacja AMQP 0-9-1 używana przez freerest: metody (klasa, metoda, argumenty) i właściwości treści."""

from typing import Any

# (klasa, metoda) → (nazwa, argumenty); typy: octet short long longlong shortstr longstr bit table timestamp
METHODS: dict[tuple[int, int], tuple[str, list[tuple[str, str]]]] = {
    (10, 10): (
        "connection.start",
        [
            ("version_major", "octet"),
            ("version_minor", "octet"),
            ("server_properties", "table"),
            ("mechanisms", "longstr"),
            ("locales", "longstr"),
        ],
    ),
    (10, 11): (
        "connection.start_ok",
        [
            ("client_properties", "table"),
            ("mechanism", "shortstr"),
            ("response", "longstr"),
            ("locale", "shortstr"),
        ],
    ),
    (10, 30): (
        "connection.tune",
        [("channel_max", "short"), ("frame_max", "long"), ("heartbeat", "short")],
    ),
    (10, 31): (
        "connection.tune_ok",
        [("channel_max", "short"), ("frame_max", "long"), ("heartbeat", "short")],
    ),
    (10, 40): (
        "connection.open",
        [("virtual_host", "shortstr"), ("reserved1", "shortstr"), ("reserved2", "bit")],
    ),
    (10, 41): ("connection.open_ok", [("reserved1", "shortstr")]),
    (10, 50): (
        "connection.close",
        [
            ("reply_code", "short"),
            ("reply_text", "shortstr"),
            ("class_id", "short"),
            ("method_id", "short"),
        ],
    ),
    (10, 51): ("connection.close_ok", []),
    (20, 10): ("channel.open", [("reserved1", "shortstr")]),
    (20, 11): ("channel.open_ok", [("reserved1", "longstr")]),
    (20, 20): ("channel.flow", [("active", "bit")]),
    (20, 21): ("channel.flow_ok", [("active", "bit")]),
    (20, 40): (
        "channel.close",
        [
            ("reply_code", "short"),
            ("reply_text", "shortstr"),
            ("class_id", "short"),
            ("method_id", "short"),
        ],
    ),
    (20, 41): ("channel.close_ok", []),
    (40, 10): (
        "exchange.declare",
        [
            ("reserved1", "short"),
            ("exchange", "shortstr"),
            ("type", "shortstr"),
            ("passive", "bit"),
            ("durable", "bit"),
            ("auto_delete", "bit"),
            ("internal", "bit"),
            ("no_wait", "bit"),
            ("arguments", "table"),
        ],
    ),
    (40, 11): ("exchange.declare_ok", []),
    (40, 20): (
        "exchange.delete",
        [
            ("reserved1", "short"),
            ("exchange", "shortstr"),
            ("if_unused", "bit"),
            ("no_wait", "bit"),
        ],
    ),
    (40, 21): ("exchange.delete_ok", []),
    (40, 30): (
        "exchange.bind",
        [
            ("reserved1", "short"),
            ("destination", "shortstr"),
            ("source", "shortstr"),
            ("routing_key", "shortstr"),
            ("no_wait", "bit"),
            ("arguments", "table"),
        ],
    ),
    (40, 40): (
        "exchange.unbind",
        [
            ("reserved1", "short"),
            ("destination", "shortstr"),
            ("source", "shortstr"),
            ("routing_key", "shortstr"),
            ("no_wait", "bit"),
            ("arguments", "table"),
        ],
    ),
    (50, 10): (
        "queue.declare",
        [
            ("reserved1", "short"),
            ("queue", "shortstr"),
            ("passive", "bit"),
            ("durable", "bit"),
            ("exclusive", "bit"),
            ("auto_delete", "bit"),
            ("no_wait", "bit"),
            ("arguments", "table"),
        ],
    ),
    (50, 11): (
        "queue.declare_ok",
        [("queue", "shortstr"), ("message_count", "long"), ("consumer_count", "long")],
    ),
    (50, 20): (
        "queue.bind",
        [
            ("reserved1", "short"),
            ("queue", "shortstr"),
            ("exchange", "shortstr"),
            ("routing_key", "shortstr"),
            ("no_wait", "bit"),
            ("arguments", "table"),
        ],
    ),
    (50, 21): ("queue.bind_ok", []),
    (50, 30): ("queue.purge", [("reserved1", "short"), ("queue", "shortstr"), ("no_wait", "bit")]),
    (50, 31): ("queue.purge_ok", [("message_count", "long")]),
    (50, 40): (
        "queue.delete",
        [
            ("reserved1", "short"),
            ("queue", "shortstr"),
            ("if_unused", "bit"),
            ("if_empty", "bit"),
            ("no_wait", "bit"),
        ],
    ),
    (50, 41): ("queue.delete_ok", [("message_count", "long")]),
    (50, 50): (
        "queue.unbind",
        [
            ("reserved1", "short"),
            ("queue", "shortstr"),
            ("exchange", "shortstr"),
            ("routing_key", "shortstr"),
            ("arguments", "table"),
        ],
    ),
    (50, 51): ("queue.unbind_ok", []),
    (60, 10): (
        "basic.qos",
        [("prefetch_size", "long"), ("prefetch_count", "short"), ("global", "bit")],
    ),
    (60, 11): ("basic.qos_ok", []),
    (60, 20): (
        "basic.consume",
        [
            ("reserved1", "short"),
            ("queue", "shortstr"),
            ("consumer_tag", "shortstr"),
            ("no_local", "bit"),
            ("no_ack", "bit"),
            ("exclusive", "bit"),
            ("no_wait", "bit"),
            ("arguments", "table"),
        ],
    ),
    (60, 21): ("basic.consume_ok", [("consumer_tag", "shortstr")]),
    (60, 30): ("basic.cancel", [("consumer_tag", "shortstr"), ("no_wait", "bit")]),
    (60, 31): ("basic.cancel_ok", [("consumer_tag", "shortstr")]),
    (60, 40): (
        "basic.publish",
        [
            ("reserved1", "short"),
            ("exchange", "shortstr"),
            ("routing_key", "shortstr"),
            ("mandatory", "bit"),
            ("immediate", "bit"),
        ],
    ),
    (60, 50): (
        "basic.return",
        [
            ("reply_code", "short"),
            ("reply_text", "shortstr"),
            ("exchange", "shortstr"),
            ("routing_key", "shortstr"),
        ],
    ),
    (60, 60): (
        "basic.deliver",
        [
            ("consumer_tag", "shortstr"),
            ("delivery_tag", "longlong"),
            ("redelivered", "bit"),
            ("exchange", "shortstr"),
            ("routing_key", "shortstr"),
        ],
    ),
    (60, 70): ("basic.get", [("reserved1", "short"), ("queue", "shortstr"), ("no_ack", "bit")]),
    (60, 71): (
        "basic.get_ok",
        [
            ("delivery_tag", "longlong"),
            ("redelivered", "bit"),
            ("exchange", "shortstr"),
            ("routing_key", "shortstr"),
            ("message_count", "long"),
        ],
    ),
    (60, 72): ("basic.get_empty", [("reserved1", "shortstr")]),
    (60, 80): ("basic.ack", [("delivery_tag", "longlong"), ("multiple", "bit")]),
    (60, 90): ("basic.reject", [("delivery_tag", "longlong"), ("requeue", "bit")]),
    (60, 100): ("basic.recover_async", [("requeue", "bit")]),
    (60, 110): ("basic.recover", [("requeue", "bit")]),
    (60, 111): ("basic.recover_ok", []),
    (60, 120): (
        "basic.nack",
        [("delivery_tag", "longlong"), ("multiple", "bit"), ("requeue", "bit")],
    ),
    (85, 10): ("confirm.select", [("no_wait", "bit")]),
    (85, 11): ("confirm.select_ok", []),
}
BY_NAME: dict[str, Any] = {name: (ids, args) for ids, (name, args) in METHODS.items()}

PROPERTIES = [
    ("content_type", "shortstr"),
    ("content_encoding", "shortstr"),
    ("headers", "table"),
    ("delivery_mode", "octet"),
    ("priority", "octet"),
    ("correlation_id", "shortstr"),
    ("reply_to", "shortstr"),
    ("expiration", "shortstr"),
    ("message_id", "shortstr"),
    ("timestamp", "timestamp"),
    ("type", "shortstr"),
    ("user_id", "shortstr"),
    ("app_id", "shortstr"),
    ("cluster_id", "shortstr"),
]
