"""Budowanie łączników v2 w testach: usługa B z jedną operacją, usługa C z jedną operacją, połączenie."""

from typing import Any

EX_OP = "ex1"
TG_OP = "tg1"


def connector(
    *,
    name: str = "Zamówienia",
    slug: str = "zam",
    exposed: dict[str, Any] | None = None,
    exposed_op: dict[str, Any] | None = None,
    target: dict[str, Any] | None = None,
    target_op: dict[str, Any] | None = None,
    route: dict[str, Any] | None = None,
    credential_id: str = "",
) -> dict[str, Any]:
    ex_svc = {"id": "exs", "slug": "api", "name": "API", "kind": "rest", **(exposed or {})}
    ex_svc["operations"] = [
        {"id": EX_OP, "method": "POST", "path": "/orders", **(exposed_op or {})}
    ]
    tg_svc = {
        "id": "tgs",
        "slug": "sklep",
        "name": "Sklep",
        "kind": "rest",
        "base_url": "http://c.local",
        **(target or {}),
    }
    tg_svc["operations"] = [{"id": TG_OP, "method": "POST", "path": "/orders", **(target_op or {})}]
    return {
        "name": name,
        "slug": slug,
        "exposed": {"services": [ex_svc]},
        "target": {"credential_id": credential_id, "services": [tg_svc]},
        "routes": [{"exposed_op": EX_OP, "target_op": TG_OP, **(route or {})}],
    }
