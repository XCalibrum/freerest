"""openapi: import definicji OpenAPI/Swagger (JSON albo YAML) i WSDL/XSD (XML) do paczek mocków."""

from modules.openapi.converter import convert
from modules.openapi.operations import operation_schemas
from modules.openapi.service import import_definition, parse_definition, preview
from modules.openapi.wsdl import convert_wsdl

__all__ = [
    "convert",
    "convert_wsdl",
    "import_definition",
    "operation_schemas",
    "parse_definition",
    "preview",
]
