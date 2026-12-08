"""identity: użytkownik i uprawnienia (stub do aktywacji logowania)."""

from modules.identity.deps import ADMIN_ID, current_user, require
from modules.identity.models import Owned, User

__all__ = ["ADMIN_ID", "Owned", "User", "current_user", "require"]
