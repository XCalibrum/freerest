"""Wspólne dla obsługi API: kody błędów Kafki i opis połączenia."""

import itertools
from dataclasses import dataclass
from typing import Any

NONE, OFFSET_OUT_OF_RANGE, CORRUPT_MESSAGE, UNKNOWN_TOPIC = 0, 1, 2, 3
LEADER_NOT_AVAILABLE, MESSAGE_TOO_LARGE, INVALID_RECORD = 5, 10, 87
UNSUPPORTED_COMPRESSION, UNKNOWN_SERVER_ERROR = 76, -1
INVALID_TOPIC, ILLEGAL_GENERATION, INCONSISTENT_GROUP_PROTOCOL = 17, 22, 23
UNKNOWN_MEMBER_ID, REBALANCE_IN_PROGRESS, TOPIC_ALREADY_EXISTS, INVALID_PARTITIONS = 25, 27, 36, 37
UNKNOWN_OPS = -(2**31)
producer_ids = itertools.count(1000)


@dataclass
class Conn:
    """Kto jest po drugiej stronie połączenia i jak się przedstawiamy w Metadata."""

    client_id: str
    peer: str
    host: str
    port: int
    coordinator: Any = None  # Coordinator brokera (grupy konsumentów)
    announced: bool = False  # czy log brokera zapisał już „nowe połączenie” (po pierwszym żądaniu)

    @property
    def source(self) -> str:
        return f"kafka:{self.client_id or 'klient'}@{self.peer}"
