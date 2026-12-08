"""Schematy API grup konsumentów (protokół „classic”) i administracji tematami."""

from modules.kafka_wire.schemas import Api

FIND_COORDINATOR = Api(
    10,
    "FindCoordinator",
    0,
    4,
    3,
    request=[
        ("key", "str", 0, 3),
        ("key_type", "i8", 1, None),
        ("coordinator_keys", ("arr", "str"), 4, None),
    ],
    response=[
        ("throttle_time_ms", "i32", 1, None),
        ("error_code", "i16", 0, 3),
        ("error_message", "nstr", 1, 3),
        ("node_id", "i32", 0, 3),
        ("host", "str", 0, 3),
        ("port", "i32", 0, 3),
        (
            "coordinators",
            (
                "arr",
                [
                    ("key", "str", 4, None),
                    ("node_id", "i32", 4, None),
                    ("host", "str", 4, None),
                    ("port", "i32", 4, None),
                    ("error_code", "i16", 4, None),
                    ("error_message", "nstr", 4, None),
                ],
            ),
            4,
            None,
        ),
    ],
)

JOIN_GROUP = Api(
    11,
    "JoinGroup",
    0,
    9,
    6,
    request=[
        ("group_id", "str", 0, None),
        ("session_timeout_ms", "i32", 0, None),
        ("rebalance_timeout_ms", "i32", 1, None),
        ("member_id", "str", 0, None),
        ("group_instance_id", "nstr", 5, None),
        ("protocol_type", "str", 0, None),
        ("protocols", ("arr", [("name", "str", 0, None), ("metadata", "bytes", 0, None)]), 0, None),
        ("reason", "nstr", 8, None),
    ],
    response=[
        ("throttle_time_ms", "i32", 2, None),
        ("error_code", "i16", 0, None),
        ("generation_id", "i32", 0, None),
        ("protocol_type", "nstr", 7, None),
        ("protocol_name", "nstr", 0, None),
        ("leader", "str", 0, None),
        ("skip_assignment", "bool", 9, None),
        ("member_id", "str", 0, None),
        (
            "members",
            (
                "arr",
                [
                    ("member_id", "str", 0, None),
                    ("group_instance_id", "nstr", 5, None),
                    ("metadata", "bytes", 0, None),
                ],
            ),
            0,
            None,
        ),
    ],
)

SYNC_GROUP = Api(
    14,
    "SyncGroup",
    0,
    5,
    4,
    request=[
        ("group_id", "str", 0, None),
        ("generation_id", "i32", 0, None),
        ("member_id", "str", 0, None),
        ("group_instance_id", "nstr", 3, None),
        ("protocol_type", "nstr", 5, None),
        ("protocol_name", "nstr", 5, None),
        (
            "assignments",
            ("arr", [("member_id", "str", 0, None), ("assignment", "bytes", 0, None)]),
            0,
            None,
        ),
    ],
    response=[
        ("throttle_time_ms", "i32", 1, None),
        ("error_code", "i16", 0, None),
        ("protocol_type", "nstr", 5, None),
        ("protocol_name", "nstr", 5, None),
        ("assignment", "bytes", 0, None),
    ],
)

HEARTBEAT = Api(
    12,
    "Heartbeat",
    0,
    4,
    4,
    request=[
        ("group_id", "str", 0, None),
        ("generation_id", "i32", 0, None),
        ("member_id", "str", 0, None),
        ("group_instance_id", "nstr", 3, None),
    ],
    response=[("throttle_time_ms", "i32", 1, None), ("error_code", "i16", 0, None)],
)

LEAVE_GROUP = Api(
    13,
    "LeaveGroup",
    0,
    5,
    4,
    request=[
        ("group_id", "str", 0, None),
        ("member_id", "str", 0, 2),
        (
            "members",
            (
                "arr",
                [
                    ("member_id", "str", 3, None),
                    ("group_instance_id", "nstr", 3, None),
                    ("reason", "nstr", 5, None),
                ],
            ),
            3,
            None,
        ),
    ],
    response=[
        ("throttle_time_ms", "i32", 1, None),
        ("error_code", "i16", 0, None),
        (
            "members",
            (
                "arr",
                [
                    ("member_id", "str", 3, None),
                    ("group_instance_id", "nstr", 3, None),
                    ("error_code", "i16", 3, None),
                ],
            ),
            3,
            None,
        ),
    ],
)

OFFSET_COMMIT = Api(
    8,
    "OffsetCommit",
    2,
    8,
    8,
    request=[
        ("group_id", "str", 0, None),
        ("generation_id", "i32", 1, None),
        ("member_id", "str", 1, None),
        ("group_instance_id", "nstr", 7, None),
        ("retention_time_ms", "i64", 2, 4),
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
                                ("committed_offset", "i64", 0, None),
                                ("committed_leader_epoch", "i32", 6, None),
                                ("committed_metadata", "nstr", 0, None),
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
        ("throttle_time_ms", "i32", 3, None),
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
                            [("partition_index", "i32", 0, None), ("error_code", "i16", 0, None)],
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

OFFSET_FETCH = Api(
    9,
    "OffsetFetch",
    1,
    7,
    6,
    request=[
        ("group_id", "str", 0, None),
        (
            "topics",
            ("narr", [("name", "str", 0, None), ("partition_indexes", ("arr", "i32"), 0, None)]),
            0,
            None,
        ),
        ("require_stable", "bool", 7, None),
    ],
    response=[
        ("throttle_time_ms", "i32", 3, None),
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
                                ("committed_offset", "i64", 0, None),
                                ("committed_leader_epoch", "i32", 5, None),
                                ("metadata", "nstr", 0, None),
                                ("error_code", "i16", 0, None),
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
        ("error_code", "i16", 2, None),
    ],
)

DESCRIBE_GROUPS = Api(
    15,
    "DescribeGroups",
    0,
    5,
    5,
    request=[
        ("groups", ("arr", "str"), 0, None),
        ("include_authorized_operations", "bool", 3, None),
    ],
    response=[
        ("throttle_time_ms", "i32", 1, None),
        (
            "groups",
            (
                "arr",
                [
                    ("error_code", "i16", 0, None),
                    ("group_id", "str", 0, None),
                    ("group_state", "str", 0, None),
                    ("protocol_type", "str", 0, None),
                    ("protocol_data", "str", 0, None),
                    (
                        "members",
                        (
                            "arr",
                            [
                                ("member_id", "str", 0, None),
                                ("group_instance_id", "nstr", 4, None),
                                ("client_id", "str", 0, None),
                                ("client_host", "str", 0, None),
                                ("member_metadata", "bytes", 0, None),
                                ("member_assignment", "bytes", 0, None),
                            ],
                        ),
                        0,
                        None,
                    ),
                    ("authorized_operations", "i32", 3, None),
                ],
            ),
            0,
            None,
        ),
    ],
)

LIST_GROUPS = Api(
    16,
    "ListGroups",
    0,
    4,
    3,
    request=[("states_filter", ("arr", "str"), 4, None)],
    response=[
        ("throttle_time_ms", "i32", 1, None),
        ("error_code", "i16", 0, None),
        (
            "groups",
            (
                "arr",
                [
                    ("group_id", "str", 0, None),
                    ("protocol_type", "str", 0, None),
                    ("group_state", "str", 4, None),
                ],
            ),
            0,
            None,
        ),
    ],
)

CREATE_TOPICS = Api(
    19,
    "CreateTopics",
    2,
    7,
    5,
    request=[
        (
            "topics",
            (
                "arr",
                [
                    ("name", "str", 0, None),
                    ("num_partitions", "i32", 0, None),
                    ("replication_factor", "i16", 0, None),
                    (
                        "assignments",
                        (
                            "arr",
                            [
                                ("partition_index", "i32", 0, None),
                                ("broker_ids", ("arr", "i32"), 0, None),
                            ],
                        ),
                        0,
                        None,
                    ),
                    (
                        "configs",
                        ("arr", [("name", "str", 0, None), ("value", "nstr", 0, None)]),
                        0,
                        None,
                    ),
                ],
            ),
            0,
            None,
        ),
        ("timeout_ms", "i32", 0, None),
        ("validate_only", "bool", 1, None),
    ],
    response=[
        ("throttle_time_ms", "i32", 2, None),
        (
            "topics",
            (
                "arr",
                [
                    ("name", "str", 0, None),
                    ("topic_id", "uuid", 7, None),
                    ("error_code", "i16", 0, None),
                    ("error_message", "nstr", 1, None),
                    ("num_partitions", "i32", 5, None),
                    ("replication_factor", "i16", 5, None),
                    (
                        "configs",
                        (
                            "narr",
                            [
                                ("name", "str", 5, None),
                                ("value", "nstr", 5, None),
                                ("read_only", "bool", 5, None),
                                ("config_source", "i8", 5, None),
                                ("is_sensitive", "bool", 5, None),
                            ],
                        ),
                        5,
                        None,
                    ),
                ],
            ),
            0,
            None,
        ),
    ],
)

DELETE_TOPICS = Api(
    20,
    "DeleteTopics",
    1,
    6,
    4,
    request=[
        ("topic_names", ("arr", "str"), 0, 5),
        (
            "topics",
            ("arr", [("name", "nstr", 6, None), ("topic_id", "uuid", 6, None)]),
            6,
            None,
        ),
        ("timeout_ms", "i32", 0, None),
    ],
    response=[
        ("throttle_time_ms", "i32", 1, None),
        (
            "responses",
            (
                "arr",
                [
                    ("name", "nstr", 0, None),
                    ("topic_id", "uuid", 6, None),
                    ("error_code", "i16", 0, None),
                    ("error_message", "nstr", 5, None),
                ],
            ),
            0,
            None,
        ),
    ],
)

GROUP_APIS = [
    FIND_COORDINATOR,
    JOIN_GROUP,
    SYNC_GROUP,
    HEARTBEAT,
    LEAVE_GROUP,
    OFFSET_COMMIT,
    OFFSET_FETCH,
    DESCRIBE_GROUPS,
    LIST_GROUPS,
    CREATE_TOPICS,
    DELETE_TOPICS,
]
