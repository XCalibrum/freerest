"""Test architektury: moduły importują się tylko przez publiczne API i nie tworzą cykli."""

import ast
from collections import defaultdict
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def _module_of(path: Path) -> str | None:
    parts = path.relative_to(BACKEND).parts
    if len(parts) >= 3 and parts[0] == "modules" and parts[1] != "tests":
        return parts[1]
    return None


def _file_imports(file: Path) -> list[str]:
    tree = ast.parse(file.read_text(encoding="utf-8"))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("modules"):
            found.append(node.module)
        elif isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names if alias.name.startswith("modules"))
    return found


def _all_py() -> list[Path]:
    skipped = {".venv", ".venv-openhands", "var"}
    return [p for p in BACKEND.rglob("*.py") if not skipped & set(p.parts)]


def test_no_imports_below_init_except_deps() -> None:
    """Moduł obcy wolno importować tylko jako `modules.<x>` albo `modules.<x>.deps`."""
    bad: list[str] = []
    for file in _all_py():
        owner = _module_of(file)
        if owner is None:
            continue  # app/* i tests/* mogą po publicznym API
        for imp in _file_imports(file):
            parts = imp.split(".")
            if (
                parts[1] != owner
                and parts[1] not in {"app"}
                and len(parts) > 2
                and parts[2] != "deps"
            ):
                bad.append(f"{file.relative_to(BACKEND)}: {imp}")
    assert not bad, "importy głębiej niż publiczne API:\n" + "\n".join(bad)


def _graph() -> dict[str, set[str]]:
    graph: dict[str, set[str]] = defaultdict(set)
    for file in _all_py():
        owner = _module_of(file)
        if owner is None:
            continue
        for imp in _file_imports(file):
            parts = imp.split(".")
            if len(parts) >= 2 and parts[1] != owner:
                graph[owner].add(parts[1])
    return graph


def test_no_cycles_between_modules() -> None:
    graph = _graph()
    # DFS po kolorach: cykl gdy trafimy na węzeł "w trakcie"
    white, gray, black = 0, 1, 2
    color = {node: white for node in set(graph) | {d for deps in graph.values() for d in deps}}

    def visit(node: str, stack: list[str]) -> None:
        color[node] = gray
        for dep in graph.get(node, set()):
            if color.get(dep, white) == gray:
                raise AssertionError(f"cykl importów: {' -> '.join([*stack, node, dep])}")
            if color.get(dep, white) == white:
                visit(dep, [*stack, node])
        color[node] = black

    for node in list(color):
        if color[node] == white:
            visit(node, [])


def test_every_module_has_card_and_manifest() -> None:
    for d in sorted((BACKEND / "modules").iterdir()):
        if not d.is_dir() or d.name.startswith("__"):
            continue
        assert (d / "AGENT.md").exists(), f"{d.name} bez AGENT.md"
        assert (d / "manifest.json").exists(), f"{d.name} bez manifest.json"
        assert (d / "CHANGELOG.md").exists(), f"{d.name} bez CHANGELOG.md"
