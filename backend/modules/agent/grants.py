"""Przepustki: jednorazowy token MCP na czas jednej odpowiedzi agenta."""

import secrets
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Grant:
    conversation_id: str
    groups: tuple[str, ...]
    files_dir: Path


_grants: dict[str, Grant] = {}


def issue(grant: Grant) -> str:
    token = secrets.token_urlsafe(32)
    _grants[token] = grant
    return token


def find(authorization: str) -> Grant | None:
    scheme, _, token = authorization.partition(" ")
    return _grants.get(token.strip()) if scheme.lower() == "bearer" else None


def revoke(token: str) -> None:
    _grants.pop(token, None)
