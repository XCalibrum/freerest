"""R19: drzewo schematu, wnioskowanie z próbki i pokrycie mappingu."""

import pytest

from app.core.errors import ValidationFailed
from modules.mapping import coverage, infer_schema, schema_tree, validate_rules, walk

OPENAPI = {
    "components": {
        "schemas": {
            "Customer": {
                "type": "object",
                "required": ["first_name", "pesel"],
                "properties": {
                    "first_name": {"type": "string"},
                    "pesel": {"type": "string"},
                    "password": {"type": "string", "format": "password"},
                    "address": {"$ref": "#/components/schemas/Address"},
                    "lines": {"type": "array", "items": {"$ref": "#/components/schemas/Line"}},
                    "tags": {"type": "array", "items": {"type": "string"}},
                },
            },
            "Address": {
                "allOf": [
                    {"type": "object", "properties": {"city": {"type": "string"}}},
                    {"required": ["zip"], "properties": {"zip": {"type": "string"}}},
                ]
            },
            "Line": {
                "type": "object",
                "required": ["sku"],
                "properties": {"sku": {"type": "string"}, "qty": {"type": "integer"}},
            },
            "Pet": {
                "oneOf": [
                    {"type": "object", "properties": {"bark": {"type": "boolean"}}},
                    {"type": "object"},
                ]
            },
        }
    }
}


def _schema(name: str) -> dict:
    return {"$ref": f"#/components/schemas/{name}"}


def test_schema_tree_z_ref_allof_i_items() -> None:
    tree = schema_tree(_schema("Customer"), OPENAPI)
    nodes = {n.path: n for n in walk(tree)}
    assert set(nodes) == {
        "first_name",
        "pesel",
        "password",
        "address",
        "address.city",
        "address.zip",
        "lines",
        "lines[].sku",
        "lines[].qty",
        "tags",
    }
    assert nodes["first_name"].required and not nodes["address"].required
    assert nodes["address.zip"].required
    assert nodes["lines"].is_array and nodes["lines"].type == "array<object>"
    assert nodes["tags"].type == "array<string>" and not nodes["tags"].children
    assert nodes["password"].masked
    pet = schema_tree(_schema("Pet"), OPENAPI)
    assert [n.path for n in pet] == ["bark"]


def test_infer_schema_z_probki() -> None:
    schema = infer_schema(
        {"Id": 7, "Name": "Jan", "Active": True, "Items": [{"Sku": "A"}, {"Qty": 1.5}]}
    )
    tree = {n.path: n.type for n in walk(schema_tree(schema))}
    assert tree == {
        "Id": "integer",
        "Name": "string",
        "Active": "boolean",
        "Items": "array<object>",
        "Items[].Sku": "string",
        "Items[].Qty": "number",
    }


def test_coverage_zglasza_brak_wymaganego_pola() -> None:
    tree = schema_tree(_schema("Customer"), OPENAPI)
    rules = [{"target": "first_name", "source": "request.body.FirstName"}]
    codes = {(i["code"], i["path"]) for i in coverage(rules, tree)}
    assert ("mapping.required_unmapped", "pesel") in codes
    # adres nie jest wymagany i nic do niego nie mapujemy: jego wymagany zip nie jest zgłaszany
    assert all(path != "address.zip" for _, path in codes)
    with pytest.raises(ValidationFailed):
        validate_rules(rules, tree)


def test_coverage_nieznany_cel_transformacja_i_typ() -> None:
    tree = schema_tree(_schema("Customer"), OPENAPI)
    rules = [
        {"target": "first_name", "source": "a"},
        {"target": "pesel", "source": "b", "transform": [{"name": "to_number"}]},
        {"target": "nope", "source": "c"},
        {"target": "address.city", "source": "d", "transform": [{"name": "rot13"}]},
        {
            "foreach": {
                "source": "x",
                "target": "lines",
                "rules": [{"target": "qty", "source": "item.q"}],
            }
        },
    ]
    codes = {(i["code"], i["path"]) for i in coverage(rules, tree)}
    assert ("mapping.transform_type", "pesel") in codes
    assert ("mapping.unknown_target", "nope") in codes
    assert ("mapping.unknown_transform", "address.city") in codes
    assert ("mapping.required_unmapped", "address.zip") in codes
    assert ("mapping.required_unmapped", "lines[].sku") in codes
    assert ("mapping.required_unmapped", "first_name") not in codes
