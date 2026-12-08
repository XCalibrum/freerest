"""credentials (R17): sejf poświadczeń. Publiczne API modułu."""

from modules.credentials.apply import (
    CredentialApplyError,
    TokenCache,
    apply_credential,
    credential_headers,
    tokens,
)
from modules.credentials.kinds import KINDS, kinds_catalog
from modules.credentials.models import Credential
from modules.credentials.service import (
    ResolvedCredential,
    UsageCheck,
    create,
    delete,
    find_by_name,
    get,
    list_all,
    resolve,
    rotate,
    set_usage_checks,
    to_dict,
    update,
    used_by,
)

__all__ = [
    "KINDS",
    "Credential",
    "CredentialApplyError",
    "ResolvedCredential",
    "TokenCache",
    "UsageCheck",
    "apply_credential",
    "create",
    "credential_headers",
    "delete",
    "find_by_name",
    "get",
    "kinds_catalog",
    "list_all",
    "resolve",
    "rotate",
    "set_usage_checks",
    "to_dict",
    "tokens",
    "update",
    "used_by",
]
