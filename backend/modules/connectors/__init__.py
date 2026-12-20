"""connectors (R20): łączniki A → B → C z mappingiem i polityką błędów. Publiczne API modułu."""

from modules.connectors.engine import Outbound, run_operation
from modules.connectors.inbound import authorized, soap_inbound
from modules.connectors.listeners import on_event, on_message
from modules.connectors.models import ConnectorDef, ConnectorRun, SaferEntry
from modules.connectors.packaging import Packager, apply_connectors, export_connectors
from modules.connectors.safer import start_safer, stop_safer
from modules.connectors.service import (
    contract,
    create,
    credential_usage,
    duplicate,
    get,
    list_all,
    list_runs,
    record_run,
    remove,
    to_dict,
    update,
    warnings,
)
from modules.connectors.transports.registry import close_clients
from modules.connectors.xml_mapping import XmlBody

__all__ = [
    "ConnectorDef",
    "ConnectorRun",
    "Outbound",
    "Packager",
    "SaferEntry",
    "XmlBody",
    "apply_connectors",
    "authorized",
    "close_clients",
    "contract",
    "create",
    "credential_usage",
    "duplicate",
    "export_connectors",
    "get",
    "list_all",
    "list_runs",
    "on_event",
    "on_message",
    "record_run",
    "remove",
    "run_operation",
    "soap_inbound",
    "start_safer",
    "stop_safer",
    "to_dict",
    "update",
    "warnings",
]
