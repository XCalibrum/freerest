"""Nowe nazwy kanałów przy imporcie paczki: kopia systemu z własnymi tematami i kolejkami.

Tematy, kolejki i exchange mają nazwy globalne. Paczka wczytana obok oryginału bez zmiany nazw
przepięłaby istniejące kanały do kopii, dlatego import przyjmuje mapę `rename_channels`
(stara nazwa → nowa) i przepisuje nią całą paczkę, zanim cokolwiek zapisze.
"""

import copy
from typing import Any

from app.core.errors import DomainError
from app.core.text import channel_name

# klucze, pod którymi specyfikacja endpointu i łącznik trzymają nazwę kanału
_REF_KEYS = ("topic", "queue", "exchange", "routing_key")


def full_map(pkg: dict[str, Any], explicit: dict[str, str]) -> dict[str, str]:
    """Mapa podana przez użytkownika plus nazwy pochodne: DLQ `{q}.dlq` i DLX `{q}.dlx` za kolejką."""
    mapping: dict[str, str] = {}
    for old, new in explicit.items():
        old, new = str(old).strip(), channel_name(str(new))
        if old and new and old != new:
            mapping[old] = new
    for q in pkg.get("queues", []):
        root = _field(q, "dead_letter_of")
        slug = _slug(q)
        if root and root in mapping and slug not in mapping and slug.startswith(root):
            mapping[slug] = mapping[root] + slug[len(root) :]
    for q in pkg.get("queues", []):
        slug = _slug(q)
        if not _field(q, "dead_letter_of") and slug in mapping:
            mapping.setdefault(f"{slug}.dlx", f"{mapping[slug]}.dlx")
    targets = list(mapping.values())
    doubled = sorted({n for n in targets if targets.count(n) > 1})
    if doubled:
        raise DomainError(
            "packages.channel_duplicate",
            f"Ta sama nowa nazwa dla kilku kanałów: {', '.join(doubled)}.",
            issues=doubled,
        )
    return mapping


def rename(pkg: dict[str, Any], mapping: dict[str, str]) -> dict[str, Any]:
    """Kopia paczki z kanałami pod nowymi nazwami (definicje, bindingi, argumenty DLX, odwołania)."""
    if not mapping:
        return pkg
    out = copy.deepcopy(pkg)
    m = mapping.get
    topics = []
    for t in out.get("topics", []):
        t = dict(t) if isinstance(t, dict) else {"slug": str(t)}
        old = _slug(t)
        if old in mapping:
            if t.get("name", old) == old:
                t["name"] = mapping[old]
            t["slug"] = mapping[old]
        topics.append(t)
    if "topics" in out:
        out["topics"] = topics
    for e in out.get("exchanges", []):
        e["name"] = m(e.get("name", ""), e.get("name", ""))
    queues = []
    for q in out.get("queues", []):
        q = dict(q) if isinstance(q, dict) else {"slug": str(q)}
        old = _slug(q)
        if old in mapping:
            if q.get("name", old) == old:
                q["name"] = mapping[old]
            q["slug"] = mapping[old]
        for key in ("dead_letter_of", "exchange", "routing_key"):
            if q.get(key):
                q[key] = m(q[key], q[key])
        args = q.get("arguments")
        if isinstance(args, dict):
            for key in ("x-dead-letter-exchange", "x-dead-letter-routing-key"):
                if isinstance(args.get(key), str):
                    args[key] = m(args[key], args[key])
        queues.append(q)
    if "queues" in out:
        out["queues"] = queues
    for b in out.get("bindings", []):
        for key in ("exchange", "queue", "routing_key"):
            if isinstance(b.get(key), str):
                b[key] = m(b[key], b[key])
    for ep in out.get("endpoints", []):
        _rename_refs(ep.get("spec"), mapping)
    _rename_refs(out.get("connectors"), mapping)
    return out


def _rename_refs(node: Any, mapping: dict[str, str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key in _REF_KEYS and isinstance(value, str) and value in mapping:
                node[key] = mapping[value]
            else:
                _rename_refs(value, mapping)
    elif isinstance(node, list):
        for item in node:
            _rename_refs(item, mapping)


def _slug(item: Any) -> str:
    return str(item.get("slug", "")) if isinstance(item, dict) else str(item)


def _field(item: Any, key: str) -> str:
    return str(item.get(key) or "") if isinstance(item, dict) else ""
