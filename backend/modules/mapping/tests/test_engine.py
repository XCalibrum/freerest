"""R19: ścieżki i wykonanie reguł mappingu."""

import pytest

from modules.mapping import MISSING, MappingError, apply_mapping, get_path, set_path

REQ = {
    "request": {
        "body": {
            "FirstName": "Jan",
            "LastName": "Kowalski",
            "Pesel__c": "90010112345",
            "Items": [
                {"Sku": "A", "Qty": "2", "Tags": [{"v": "x"}, {"v": "y"}]},
                {"Sku": "B", "Qty": "1", "Tags": []},
            ],
        }
    }
}


def test_get_i_set_path() -> None:
    data = {"a": {"b": [{"c": 1}, {"c": 2}]}}
    assert get_path(data, "a.b[1].c") == 2
    assert get_path(data, "a.b[].c") == [1, 2]
    assert get_path(data, "a.x") is MISSING
    out = set_path({}, "x.items[].v", [1, 2])
    assert out == {"x": {"items": [{"v": 1}, {"v": 2}]}}
    assert set_path({}, "a[1]", "z") == {"a": [None, "z"]}


def test_mapowanie_plaskie_i_zagniezdzone() -> None:
    rules = [
        {"target": "first_name", "source": "request.body.FirstName"},
        {"target": "customer.pesel", "source": "request.body.Pesel__c"},
        {"target": "customer.country", "const": "PL"},
        {"target": "label", "template": "{{request.body.LastName}}, {{request.body.FirstName}}"},
    ]
    assert apply_mapping(rules, REQ) == {
        "first_name": "Jan",
        "customer": {"pesel": "90010112345", "country": "PL"},
        "label": "Kowalski, Jan",
    }


def test_brak_zrodla_pomija_pole_chyba_ze_default() -> None:
    rules = [
        {"target": "missing", "source": "request.body.Nope"},
        {
            "target": "status",
            "source": "request.body.Nope",
            "transform": [{"name": "default", "args": {"value": "NEW"}}],
        },
    ]
    assert apply_mapping(rules, REQ) == {"status": "NEW"}


def test_tablica_przez_foreach_i_tablica_w_tablicy() -> None:
    rules = [
        {
            "foreach": {
                "source": "request.body.Items",
                "target": "lines",
                "rules": [
                    {"target": "sku", "source": "item.Sku"},
                    {"target": "qty", "source": "item.Qty", "transform": [{"name": "to_number"}]},
                    {"target": "no", "source": "index"},
                    {
                        "foreach": {
                            "source": "item.Tags",
                            "target": "tags",
                            "rules": [{"target": "value", "source": "item.v"}],
                        }
                    },
                ],
            }
        }
    ]
    assert apply_mapping(rules, REQ) == {
        "lines": [
            {"sku": "A", "qty": 2, "no": 0, "tags": [{"value": "x"}, {"value": "y"}]},
            {"sku": "B", "qty": 1, "no": 1, "tags": []},
        ]
    }


def test_sciezka_z_kazdym_elementem_i_transformacja_po_elementach() -> None:
    rules = [
        {"target": "skus[]", "source": "request.body.Items[].Sku", "transform": [{"name": "lower"}]}
    ]
    assert apply_mapping(rules, REQ) == {"skus": ["a", "b"]}


def test_lista_zrodel_z_concat() -> None:
    rules = [
        {
            "target": "full_name",
            "source": ["request.body.FirstName", "request.body.LastName"],
            "transform": [{"name": "concat", "args": {"sep": " "}}],
        }
    ]
    assert apply_mapping(rules, REQ) == {"full_name": "Jan Kowalski"}


def test_blad_transformacji_wskazuje_pole() -> None:
    rules = [
        {"target": "n", "source": "request.body.FirstName", "transform": [{"name": "to_number"}]}
    ]
    with pytest.raises(MappingError) as exc:
        apply_mapping(rules, REQ)
    assert exc.value.target == "n"
