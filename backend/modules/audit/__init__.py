"""audit: dziennik zdarzeń aplikacji."""

from modules.audit.models import AuditLog
from modules.audit.service import log_action

__all__ = ["AuditLog", "log_action"]
