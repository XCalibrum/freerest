"""Routing exchange → kolejki dokładnie jak w RabbitMQ (direct, topic z `*`/`#`, fanout, headers)."""

from typing import Any


def topic_match(pattern: str, key: str) -> bool:
    """`*` = dokładnie jedno słowo, `#` = zero lub więcej słów (słowa rozdzielone kropką)."""
    pat = pattern.split(".") if pattern else []
    words = key.split(".") if key else []

    def go(i: int, j: int) -> bool:
        if i == len(pat):
            return j == len(words)
        if pat[i] == "#":
            return any(go(i + 1, k) for k in range(j, len(words) + 1))
        if j == len(words):
            return False
        return (pat[i] == "*" or pat[i] == words[j]) and go(i + 1, j + 1)

    return go(0, 0)


def headers_match(arguments: dict[str, Any], headers: dict[str, Any]) -> bool:
    """`x-match: all` (domyślnie) albo `any`; klucze `x-*` nie biorą udziału w dopasowaniu."""
    mode = str(arguments.get("x-match", "all"))
    wanted = {k: v for k, v in arguments.items() if not str(k).startswith("x-")}
    if not wanted:
        return mode == "all"
    hits = [str(headers.get(k)) == str(v) for k, v in wanted.items() if k in headers]
    if mode.startswith("any"):
        return any(hits)
    return len(hits) == len(wanted) and all(hits)


def binding_matches(
    exchange_type: str,
    binding_key: str,
    arguments: dict[str, Any],
    routing_key: str,
    headers: dict[str, Any],
) -> bool:
    if exchange_type == "fanout":
        return True
    if exchange_type == "direct":
        return binding_key == routing_key
    if exchange_type == "topic":
        return topic_match(binding_key, routing_key)
    if exchange_type == "headers":
        return headers_match(arguments, headers)
    return False
