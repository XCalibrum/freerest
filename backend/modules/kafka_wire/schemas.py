"""Schematy żądań i odpowiedzi obsługiwanych API Kafki (zgodnie z `clients/src/main/resources/common/message`).

Każde API: klucz, zakres wersji, wersja od której jest „flexible”, schemat żądania i odpowiedzi.
Zakresy dobrane tak, żeby obejmowały to, co negocjują aiokafka, librdkafka i kafka-clients 3.x/4.x.
"""

from dataclasses import dataclass

from modules.kafka_wire.codec import Schema


@dataclass(frozen=True)
class Api:
    key: int
    name: str
    min_version: int
    max_version: int
    flexible_from: int
    request: Schema
    response: Schema


I32_ARR = ("arr", "i32")

API_VERSIONS = Api(
    18,
    "ApiVersions",
    0,
    3,
    3,
    request=[("client_software_name", "str", 3, None), ("client_software_version", "str", 3, None)],
    response=[
        ("error_code", "i16", 0, None),
        (
            "api_keys",
            (
                "arr",
                [
                    ("api_key", "i16", 0, None),
                    ("min_version", "i16", 0, None),
                    ("max_version", "i16", 0, None),
                ],
            ),
            0,
            None,
        ),
        ("throttle_time_ms", "i32", 1, None),
    ],
)

METADATA = Api(
    3,
    "Metadata",
    1,
    12,
    9,
    request=[
        ("topics", ("narr", [("topic_id", "uuid", 10, None), ("name", "nstr", 0, None)]), 0, None),
        ("allow_auto_topic_creation", "bool", 4, None),
        ("include_cluster_authorized_operations", "bool", 8, 10),
        ("include_topic_authorized_operations", "bool", 8, None),
    ],
    response=[
        ("throttle_time_ms", "i32", 3, None),
        (
            "brokers",
            (
                "arr",
                [
                    ("node_id", "i32", 0, None),
                    ("host", "str", 0, None),
                    ("port", "i32", 0, None),
                    ("rack", "nstr", 1, None),
                ],
            ),
            0,
            None,
        ),
        ("cluster_id", "nstr", 2, None),
        ("controller_id", "i32", 1, None),
        (
            "topics",
            (
                "arr",
                [
                    ("error_code", "i16", 0, None),
                    ("name", "nstr", 0, None),
                    ("topic_id", "uuid", 10, None),
                    ("is_internal", "bool", 1, None),
                    (
                        "partitions",
                        (
                            "arr",
                            [
                                ("error_code", "i16", 0, None),
                                ("partition_index", "i32", 0, None),
                                ("leader_id", "i32", 0, None),
                                ("leader_epoch", "i32", 7, None),
                                ("replica_nodes", I32_ARR, 0, None),
                                ("isr_nodes", I32_ARR, 0, None),
                                ("offline_replicas", I32_ARR, 5, None),
                            ],
                        ),
                        0,
                        None,
                    ),
                    ("topic_authorized_operations", "i32", 8, None),
                ],
            ),
            0,
            None,
        ),
        ("cluster_authorized_operations", "i32", 8, 10),
    ],
)

PRODUCE = Api(
    0,
    "Produce",
    3,
    9,
    9,
    request=[
        ("transactional_id", "nstr", 3, None),
        ("acks", "i16", 0, None),
        ("timeout_ms", "i32", 0, None),
        (
            "topic_data",
            (
                "arr",
                [
                    ("name", "str", 0, None),
                    (
                        "partition_data",
                        ("arr", [("index", "i32", 0, None), ("records", "nbytes", 0, None)]),
                        0,
                        None,
                    ),
                ],
            ),
            0,
            None,
        ),
    ],
    response=[
        (
            "responses",
            (
                "arr",
                [
                    ("name", "str", 0, None),
                    (
                        "partition_responses",
                        (
                            "arr",
                            [
                                ("index", "i32", 0, None),
                                ("error_code", "i16", 0, None),
                                ("base_offset", "i64", 0, None),
                                ("log_append_time_ms", "i64", 2, None),
                                ("log_start_offset", "i64", 5, None),
                                (
                                    "record_errors",
                                    (
                                        "arr",
                                        [
                                            ("batch_index", "i32", 8, None),
                                            ("batch_index_error_message", "nstr", 8, None),
                                        ],
                                    ),
                                    8,
                                    None,
                                ),
                                ("error_message", "nstr", 8, None),
                            ],
                        ),
                        0,
                        None,
                    ),
                ],
            ),
            0,
            None,
        ),
        ("throttle_time_ms", "i32", 1, None),
    ],
)

FETCH = Api(
    1,
    "Fetch",
    4,
    12,
    12,
    request=[
        ("replica_id", "i32", 0, None),
        ("max_wait_ms", "i32", 0, None),
        ("min_bytes", "i32", 0, None),
        ("max_bytes", "i32", 3, None),
        ("isolation_level", "i8", 4, None),
        ("session_id", "i32", 7, None),
        ("session_epoch", "i32", 7, None),
        (
            "topics",
            (
                "arr",
                [
                    ("topic", "str", 0, None),
                    (
                        "partitions",
                        (
                            "arr",
                            [
                                ("partition", "i32", 0, None),
                                ("current_leader_epoch", "i32", 9, None),
                                ("fetch_offset", "i64", 0, None),
                                ("last_fetched_epoch", "i32", 12, None),
                                ("log_start_offset", "i64", 5, None),
                                ("partition_max_bytes", "i32", 0, None),
                            ],
                        ),
                        0,
                        None,
                    ),
                ],
            ),
            0,
            None,
        ),
        (
            "forgotten_topics_data",
            ("arr", [("topic", "str", 7, None), ("partitions", I32_ARR, 7, None)]),
            7,
            None,
        ),
        ("rack_id", "str", 11, None),
    ],
    response=[
        ("throttle_time_ms", "i32", 1, None),
        ("error_code", "i16", 7, None),
        ("session_id", "i32", 7, None),
        (
            "responses",
            (
                "arr",
                [
                    ("topic", "str", 0, None),
                    (
                        "partitions",
                        (
                            "arr",
                            [
                                ("partition_index", "i32", 0, None),
                                ("error_code", "i16", 0, None),
                                ("high_watermark", "i64", 0, None),
                                ("last_stable_offset", "i64", 4, None),
                                ("log_start_offset", "i64", 5, None),
                                (
                                    "aborted_transactions",
                                    (
                                        "narr",
                                        [
                                            ("producer_id", "i64", 4, None),
                                            ("first_offset", "i64", 4, None),
                                        ],
                                    ),
                                    4,
                                    None,
                                ),
                                ("preferred_read_replica", "i32", 11, None),
                                ("records", "nbytes", 0, None),
                            ],
                        ),
                        0,
                        None,
                    ),
                ],
            ),
            0,
            None,
        ),
    ],
)

LIST_OFFSETS = Api(
    2,
    "ListOffsets",
    1,
    7,
    6,
    request=[
        ("replica_id", "i32", 0, None),
        ("isolation_level", "i8", 2, None),
        (
            "topics",
            (
                "arr",
                [
                    ("name", "str", 0, None),
                    (
                        "partitions",
                        (
                            "arr",
                            [
                                ("partition_index", "i32", 0, None),
                                ("current_leader_epoch", "i32", 4, None),
                                ("timestamp", "i64", 0, None),
                            ],
                        ),
                        0,
                        None,
                    ),
                ],
            ),
            0,
            None,
        ),
    ],
    response=[
        ("throttle_time_ms", "i32", 2, None),
        (
            "topics",
            (
                "arr",
                [
                    ("name", "str", 0, None),
                    (
                        "partitions",
                        (
                            "arr",
                            [
                                ("partition_index", "i32", 0, None),
                                ("error_code", "i16", 0, None),
                                ("timestamp", "i64", 1, None),
                                ("offset", "i64", 1, None),
                                ("leader_epoch", "i32", 4, None),
                            ],
                        ),
                        0,
                        None,
                    ),
                ],
            ),
            0,
            None,
        ),
    ],
)

INIT_PRODUCER_ID = Api(
    22,
    "InitProducerId",
    0,
    4,
    2,
    request=[
        ("transactional_id", "nstr", 0, None),
        ("transaction_timeout_ms", "i32", 0, None),
        ("producer_id", "i64", 3, None),
        ("producer_epoch", "i16", 3, None),
    ],
    response=[
        ("throttle_time_ms", "i32", 0, None),
        ("error_code", "i16", 0, None),
        ("producer_id", "i64", 0, None),
        ("producer_epoch", "i16", 0, None),
    ],
)

APIS: dict[int, Api] = {
    api.key: api for api in (API_VERSIONS, METADATA, PRODUCE, FETCH, LIST_OFFSETS, INIT_PRODUCER_ID)
}
