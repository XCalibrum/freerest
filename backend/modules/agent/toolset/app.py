"""Narzędzia: paczki, foldery, brokery, ustawienia, dzienniki oraz narzędzia wspólne."""

from functools import partial

from modules.agent.formats import FORMATS
from modules.agent.toolset.local import (
    describe_format,
    import_package,
    list_attachments,
    read_attachment,
)
from modules.agent.toolset.spec import COMMON, AgentTool, api_tool, num, obj, text

_t = partial(api_tool, "app")
_COLOR = text("", "blue", "green", "amber", "violet", "rose")

TOOLS: list[AgentTool] = [
    _t("list_packages", "GET /api/packages", "Gotowe paczki przykładowe i stan instalacji."),
    _t("get_package", "GET /api/packages/{slug}", "Zawartość gotowej paczki.", {"slug": text()}),
    _t(
        "install_package",
        "POST /api/packages/{slug}/install",
        "Instaluje gotową paczkę. Uwaga: system o tym samym kluczu zostanie zastąpiony.",
        {"slug": text()},
    ),
    AgentTool(
        "import_package",
        "app",
        "Importuje paczkę JSON (system, usługi, endpointy, obiekty, kanały, rekordy, łączniki) jednym "
        "krokiem. Uwaga: system o tym samym kluczu zostanie zastąpiony.",
        {
            "package": obj("Paczka wg describe_format(package)."),
            "file": text("Zamiast treści: nazwa załącznika z paczką JSON."),
        },
        handler=import_package,
    ),
    _t(
        "export_package",
        "GET /api/packages/{slug}/export",
        "Eksport systemu jako paczka JSON (bez rekordów).",
        {"slug": text("Klucz systemu.")},
    ),
    _t(
        "export_connector",
        "GET /api/packages/connectors/{ref}/export",
        "Eksport łącznika jako paczka JSON (bez sekretów).",
        {"ref": text("Id albo klucz łącznika.")},
    ),
    _t(
        "list_folders",
        "GET /api/folders",
        "Foldery jednego rodzaju.",
        {"kind": text("", "system", "object", "connector")},
        ("kind",),
    ),
    _t(
        "create_folder",
        "POST /api/folders",
        "Tworzy folder.",
        {
            "kind": text("", "system", "object", "connector"),
            "name": text(),
            "parent": text("Klucz foldera nadrzędnego."),
            "description": text(),
            "color": _COLOR,
        },
        ("kind", "name"),
    ),
    _t(
        "update_folder",
        "PUT /api/folders/{folder_id}",
        "Zmienia folder.",
        {
            "folder_id": text(),
            "name": text(),
            "parent": text(),
            "description": text(),
            "color": _COLOR,
        },
    ),
    _t(
        "delete_folder",
        "DELETE /api/folders/{folder_id}",
        "Usuwa folder. Zawartość zostaje bez foldera.",
        {"folder_id": text()},
    ),
    _t("get_brokers", "GET /api/brokers", "Adresy i stan wbudowanych brokerów Kafki i RabbitMQ."),
    _t(
        "restart_brokers",
        "POST /api/brokers/restart",
        "Restartuje wbudowane brokery. Zrywa połączenia klientów.",
    ),
    _t("get_settings", "GET /api/settings", "Ustawienia aplikacji (host publiczny)."),
    _t(
        "update_settings",
        "PUT /api/settings",
        "Ustawia host publiczny w adresach kontraktu. Restartuje brokery.",
        {"public_host": text("Sama nazwa hosta albo IP. Pusty = nazwa komputera.")},
        ("public_host",),
    ),
    _t("list_audit", "GET /api/audit", "Dziennik zdarzeń aplikacji.", {"limit": num()}),
    _t(
        "get_live_log",
        "GET /api/live",
        "Ostatnie zdarzenia brokerów: publikacje, połączenia, błędy.",
        {"after": num("Tylko wpisy po tym numerze seq."), "limit": num()},
    ),
    _t("clear_live_log", "DELETE /api/live", "Czyści widok zdarzeń na żywo."),
    _t(
        "get_mcp_server",
        "GET /api/mcp/{kind}/{slug}",
        "Serwer MCP systemu albo łącznika: adres, nagłówki i wystawiane narzędzia.",
        {"kind": text("", "system", "connector"), "slug": text()},
    ),
    AgentTool(
        "describe_format",
        COMMON,
        "Dokładny opis formatu danych z przykładem. Czytaj przed tworzeniem złożonych elementów.",
        {"kind": text("", *FORMATS)},
        ("kind",),
        handler=describe_format,
    ),
    AgentTool(
        "list_attachments",
        COMMON,
        "Pliki dołączone przez użytkownika do tej rozmowy.",
        handler=list_attachments,
    ),
    AgentTool(
        "read_attachment",
        COMMON,
        "Czyta plik tekstowy z załączników (JSON, YAML, XML, CSV, TXT, kod).",
        {
            "name": text(),
            "offset": num("Od którego znaku (domyślnie 0)."),
            "limit": num("Ile znaków (domyślnie 20000)."),
        },
        ("name",),
        handler=read_attachment,
    ),
]
