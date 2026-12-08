"""mapping (R19): czysty silnik mappingu (drzewa schematów, reguły, transformacje, pokrycie)."""

from modules.mapping import sources
from modules.mapping.engine import MappingError, apply_mapping
from modules.mapping.paths import MISSING, get_path, parse, set_path
from modules.mapping.schema import Node, infer_schema, schema_tree, tree_dicts, walk
from modules.mapping.template import render
from modules.mapping.transforms import (
    TRANSFORMS,
    Transform,
    TransformError,
    apply_transforms,
    catalog,
)
from modules.mapping.validate import coverage, mapped_targets, validate_rules
from modules.mapping.xslt import (
    XsltError,
    compile_xslt,
    from_xml,
    mask_xml,
    parse_xml,
    to_xml,
    transform,
)

__all__ = [
    "MISSING",
    "TRANSFORMS",
    "MappingError",
    "Node",
    "Transform",
    "TransformError",
    "XsltError",
    "apply_mapping",
    "apply_transforms",
    "catalog",
    "compile_xslt",
    "coverage",
    "from_xml",
    "get_path",
    "infer_schema",
    "mapped_targets",
    "mask_xml",
    "parse",
    "parse_xml",
    "render",
    "schema_tree",
    "set_path",
    "sources",
    "to_xml",
    "transform",
    "tree_dicts",
    "validate_rules",
    "walk",
]
