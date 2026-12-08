"""R19: każda transformacja z katalogu ma test."""

import pytest

from modules.mapping import TRANSFORMS, TransformError, apply_transforms, catalog


def run(val, name, **args):
    return apply_transforms(val, [{"name": name, "args": args}], {"vars": {"x": "X"}})


def test_tekstowe() -> None:
    assert run("abc", "upper") == "ABC"
    assert run("ABC", "lower") == "abc"
    assert run("  a ", "trim") == "a"
    assert run(12, "to_string") == "12"
    assert run("Kowalski", "substring", start=0, end=3) == "Kow"
    assert run("Kowalski", "substring", start=3) == "alski"


def test_liczby_i_logiczne() -> None:
    assert run("12", "to_number") == 12
    assert run("12,5", "to_number") == 12.5
    assert run("2.345", "round", n=2) == 2.35
    assert run(2.6, "round") == 3
    assert run("tak", "to_bool") is True
    assert run("0", "to_bool") is False
    with pytest.raises(TransformError):
        run("abc", "to_number")
    with pytest.raises(TransformError):
        run("może", "to_bool")


def test_date_format_iso_na_polski() -> None:
    assert run("2026-11-30", "date_format", to="dd.MM.yyyy") == "30.11.2026"
    assert run("30.11.2026", "date_format", **{"from": "dd.MM.yyyy", "to": "iso"}) == "2026-11-30"
    assert run("2026-11-30T10:15:00Z", "date_format", to="dd.MM.yyyy HH:mm") == "30.11.2026 10:15"
    with pytest.raises(TransformError):
        run("jutro", "date_format", to="dd.MM.yyyy")


def test_concat_split_default() -> None:
    assert run(["Jan", None, "Kowalski"], "concat", sep=" ") == "Jan Kowalski"
    assert run("a, b,c", "split", sep=",") == ["a", "b", "c"]
    assert run(None, "default", value="NEW") == "NEW"
    assert run("", "default", value="NEW") == "NEW"
    assert run("OLD", "default", value="NEW") == "OLD"


def test_lookup_z_wartoscia_domyslna() -> None:
    table = {"A": "ACTIVE", "B": "BLOCKED"}
    assert run("A", "lookup", table=table) == "ACTIVE"
    assert run("Z", "lookup", table=table, fallback="UNKNOWN") == "UNKNOWN"
    assert run("Z", "lookup", table=table) == "Z"


def test_template_z_value_i_kontekstem() -> None:
    assert run("42", "template", expr="ID-{{value}}-{{vars.x}}") == "ID-42-X"


def test_katalog_i_nieznana_transformacja() -> None:
    names = {t["name"] for t in catalog()}
    assert names == set(TRANSFORMS)
    assert {"upper", "lookup", "date_format", "template"} <= names
    with pytest.raises(TransformError):
        apply_transforms("x", [{"name": "rot13"}], {})
