"""Rejestr tabel: import modeli wszystkich modułów, żeby `init_db` znał pełny schemat."""

from modules.agent import AgentConversation, AgentMessage  # noqa: F401
from modules.appsettings import AppSetting  # noqa: F401
from modules.audit import AuditLog  # noqa: F401
from modules.connectors import ConnectorDef, ConnectorRun  # noqa: F401
from modules.credentials import Credential  # noqa: F401
from modules.events import ConsumerOffset, EventLog, TopicDef  # noqa: F401
from modules.folders import FolderDef  # noqa: F401
from modules.generators import GeneratorRun  # noqa: F401
from modules.identity import User  # noqa: F401
from modules.objects import ObjectDef, ObjectRecord  # noqa: F401
from modules.packages import PackageInstall  # noqa: F401
from modules.queues import (  # noqa: F401
    BindingDef,
    ExchangeDef,
    QueueConsumer,
    QueueDef,
    QueueMessage,
)
from modules.runtime import CallLog  # noqa: F401
from modules.systems import EndpointDef, ServiceDef, SystemDef  # noqa: F401
