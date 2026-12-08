"""Walidacja pokrycia mappingu względem drzewa celu: niezmapowane wymagane pola, nieznane cele,
nieznane transformacje i niezgodny typ wyniku transformacji."""

from typing import Any

from app.core.errors import ValidationFailed
from modules.mapping.schema import Node, walk
from modules.mapping.transforms import TRANSFORMS

_COMPATIBLE = {
    "string": {"string", "any"},
    "number": {"number", "integer", "any"},
    "boolean": {"boolean", "any"},
    "array": {"array", "any"},
}


def _issue(code: str, path: str, message: str) -> dict[str, str]:
    return {"code": code, "path": path, "message": message}


def _join(prefix: str, target: str) -> str:
    return f"{prefix}[].{target}" if prefix else target


def mapped_targets(rules: list[dict[str, Any]], prefix: str = "") -> list[tuple[str, dict]]:
    """Pełne ścieżki celów (z ``[]`` dla pętli) i reguły, które je ustawiają."""
    out: list[tuple[str, dict]] = []
    for rule in rules or []:
        if "foreach" in rule:
            spec = rule["foreach"] or {}
            target = _join(prefix, str(spec.get("target") or ""))
            out.append((target, rule))
            out += mapped_targets(spec.get("rules") or [], target)
        else:
            out.append((_join(prefix, str(rule.get("target") or "")), rule))
    return out


def _base_type(node: Node) -> str:
    return "array" if node.is_array else node.type


def coverage(rules: list[dict[str, Any]], target_tree: list[Node]) -> list[dict[str, str]]:
    """Lista problemów (``code``, ``path``, ``message``). Pusta = mapping pokrywa cel."""
    issues: list[dict[str, str]] = []
    targets = mapped_targets(rules)
    nodes = {n.path: n for n in walk(target_tree)}
    mapped = {path for path, _ in targets}

    for path, rule in targets:
        steps = [] if "foreach" in rule else rule.get("transform") or []
        for step in steps:
            name = str(step.get("name", ""))
            transform = TRANSFORMS.get(name)
            if transform is None:
                issues.append(
                    _issue("mapping.unknown_transform", path, f"Nieznana transformacja „{name}”.")
                )
                continue
            args = step.get("args") or {}
            for param, spec in transform.params.items():
                if spec.get("required") and param not in args:
                    issues.append(
                        _issue(
                            "mapping.transform_args",
                            path,
                            f"Transformacja „{name}” wymaga parametru „{param}”.",
                        )
                    )
        if not nodes:
            continue
        node = nodes.get(path)
        if node is None:
            issues.append(
                _issue(
                    "mapping.unknown_target", path, f"Pole „{path}” nie istnieje w schemacie celu."
                )
            )
            continue
        if steps and (last := TRANSFORMS.get(str(steps[-1].get("name", "")))) is not None:
            allowed = _COMPATIBLE.get(last.output)
            if allowed and _base_type(node) not in allowed:
                issues.append(
                    _issue(
                        "mapping.transform_type",
                        path,
                        f"Transformacja „{steps[-1]['name']}” daje {last.output}, a pole ma typ {node.type}.",
                    )
                )

    def needed(node: Node, parent_needed: bool) -> None:
        here = node.required and parent_needed
        if here and node.path not in mapped and not node.children:
            issues.append(
                _issue(
                    "mapping.required_unmapped",
                    node.path,
                    f"Wymagane pole „{node.path}” nie ma reguły.",
                )
            )
        if here and node.children and node.path not in mapped and node.is_array:
            issues.append(
                _issue(
                    "mapping.required_unmapped",
                    node.path,
                    f"Wymagana tablica „{node.path}” nie ma reguły.",
                )
            )
            return
        # dzieci liczą się, gdy węzeł jest wymagany albo coś do niego mapujemy
        touched = any(
            p == node.path or p.startswith(f"{node.path}.") or p.startswith(f"{node.path}[]")
            for p in mapped
        )
        for child in node.children:
            needed(child, here or touched)

    for root in target_tree:
        needed(root, True)
    return issues


def validate_rules(rules: list[dict[str, Any]], target_tree: list[Node]) -> None:
    """Jak ``coverage``, ale problemy jako ``ValidationFailed`` (``issues``: „ścieżka: komunikat”)."""
    found = coverage(rules, target_tree)
    if found:
        raise ValidationFailed(
            [f"{i['path']}: {i['message']}" for i in found], "Mapping nie pokrywa celu."
        )
