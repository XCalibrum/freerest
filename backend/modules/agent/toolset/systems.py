"""Narzędzia: systemy, usługi, endpointy, awarie, import definicji i wywołanie mocka."""

from functools import partial

from modules.agent.toolset.local import call_mock, import_definition
from modules.agent.toolset.spec import AgentTool, api_tool, flag, items, num, obj, text

_t = partial(api_tool, "systems")
_SYSTEM = text("Klucz (slug) systemu.")
_SERVICE_ID = text("Id usługi (z list_services).")
_ENDPOINT_ID = text("Id endpointu (z list_endpoints).")
_MODES = ("ok", "unavailable", "timeout", "reset", "slow", "error", "bad_request")
_DELAY = text("Opóźnienie: „200” (ms), „100-300” (losowe), „2s”. Puste = bez.")

_SERVICE = {
    "description": text(),
    "delay": _DELAY,
    "error_template": text(
        "Szablon każdej odpowiedzi błędu REST (JSON jako tekst) z {{error.status|code|message|issues}}."
    ),
    "auth_fault_enabled": flag("Zepsuta autoryzacja: każde żądanie dostaje błąd."),
    "auth_fault_status": num(),
    "auth_fault_code": text(),
    "auth_fault_message": text(),
}
_DEFINITION = {
    "definition": text(
        "Treść definicji (OpenAPI, Swagger, WSDL, AsyncAPI) albo jej adres http(s)."
    ),
    "file": text("Zamiast treści: nazwa załącznika rozmowy z definicją."),
    "system": text("Klucz systemu, który powstanie."),
}

TOOLS: list[AgentTool] = [
    _t("list_systems", "GET /api/systems", "Wszystkie systemy z podsumowaniem zawartości."),
    _t("get_system", "GET /api/systems/{system_ref}", "Jeden system.", {"system_ref": _SYSTEM}),
    _t(
        "create_system",
        "POST /api/systems",
        "Tworzy system. Klucz powstaje z nazwy.",
        {"name": text(), "description": text(), "folder": text("Klucz foldera rodzaju system.")},
        ("name",),
    ),
    _t(
        "update_system",
        "PUT /api/systems/{system_id}",
        "Zmienia system. Zmiana slug przenosi adresy mocków i kanałów.",
        {
            "system_id": text("Id albo klucz systemu."),
            "name": text(),
            "slug": text("Nowa nazwa API."),
            "description": text(),
            "folder": text(),
            "mcp_enabled": flag("Wystaw system jako serwer MCP."),
            "mcp_excluded": items(
                text(), "Wyłączone z MCP: service:{slug}, topic:{slug}, queue:{slug}."
            ),
        },
    ),
    _t(
        "delete_system",
        "DELETE /api/systems/{system_id}",
        "Usuwa system razem z usługami, endpointami, tematami i kolejkami. Nieodwracalne.",
        {"system_id": text("Id albo klucz systemu.")},
    ),
    _t(
        "get_system_contract",
        "GET /api/systems/{system_ref}/access",
        "Kontrakt systemu: pełne adresy REST i SOAP, nagłówki auth, tematy, kolejki, brokery.",
        {"system_ref": _SYSTEM},
    ),
    _t(
        "get_system_openapi",
        "GET /api/systems/{system_ref}/openapi.json",
        "Dokument OpenAPI usług REST systemu.",
        {"system_ref": _SYSTEM},
    ),
    _t(
        "get_service_wsdl",
        "GET /api/systems/{system_ref}/services/{service_slug}/wsdl",
        "WSDL usługi SOAP.",
        {"system_ref": _SYSTEM, "service_slug": text()},
    ),
    _t(
        "get_system_activity",
        "GET /api/systems/{system_slug}/activity",
        "Kto i kiedy wołał system: REST, SOAP, tematy i kolejki, od najnowszych.",
        {"system_slug": _SYSTEM, "limit": num(), "offset": num()},
    ),
    _t(
        "attach_object",
        "POST /api/systems/{system_slug}/objects",
        "Przypina istniejący obiekt do systemu. Sam generuje REST i SOAP CRUD, temat i kolejkę.",
        {
            "system_slug": _SYSTEM,
            "key": text("Klucz obiektu."),
            "dead_letter": flag("Z DLT i DLQ (domyślnie tak)."),
        },
        ("key",),
    ),
    _t(
        "detach_object",
        "DELETE /api/systems/{system_slug}/objects/{object_key}",
        "Odpina obiekt i usuwa wygenerowane dla tej pary usługi i kanały. Rekordy zostają.",
        {"system_slug": _SYSTEM, "object_key": text()},
    ),
    _t(
        "list_services",
        "GET /api/systems/{system_slug}/services",
        "Usługi systemu. readonly = wygenerowane z obiektu (zmienia się je przez obiekt).",
        {"system_slug": _SYSTEM},
    ),
    _t(
        "create_service",
        "POST /api/systems/{system_slug}/services",
        "Tworzy usługę rest albo soap. Typu nie da się potem zmienić.",
        {
            "system_slug": _SYSTEM,
            "name": text("Nazwa, z niej powstaje klucz w adresie /mock/{system}/{usługa}."),
            "type": text("", "rest", "soap"),
            **_SERVICE,
        },
        ("name", "type"),
    ),
    _t(
        "update_service",
        "PUT /api/services/{service_id}",
        "Zmienia usługę. Zmiana slug przenosi adres.",
        {"service_id": _SERVICE_ID, "slug": text("Nowa nazwa w adresie."), **_SERVICE},
    ),
    _t(
        "delete_service",
        "DELETE /api/services/{service_id}",
        "Usuwa usługę z endpointami. Nieodwracalne.",
        {"service_id": _SERVICE_ID},
    ),
    _t(
        "set_service_fault",
        "PUT /api/services/{service_id}/fault",
        "Awaria całej usługi, także wygenerowanej. fault_mode=ok przywraca działanie.",
        {
            "service_id": _SERVICE_ID,
            "fault_mode": text("", *_MODES),
            "fault_status": num("Status HTTP zamiast domyślnego."),
            "fault_code": text(),
            "fault_message": text(),
            "fault_delay": _DELAY,
            "fault_body": text("Własne ciało odpowiedzi (JSON jako tekst)."),
        },
        ("fault_mode",),
    ),
    _t(
        "list_service_calls",
        "GET /api/services/{service_id}/calls",
        "Ostatnie wywołania usługi ze statusem i odpowiedzią.",
        {"service_id": _SERVICE_ID, "limit": num()},
    ),
    _t(
        "list_endpoints",
        "GET /api/services/{service_id}/endpoints",
        "Endpointy (REST) albo operacje (SOAP) usługi z pełną konfiguracją.",
        {"service_id": _SERVICE_ID},
    ),
    _t(
        "get_endpoint",
        "GET /api/endpoints/{endpoint_id}",
        "Jeden endpoint.",
        {"endpoint_id": _ENDPOINT_ID},
    ),
    _t(
        "create_endpoint",
        "POST /api/services/{service_id}/endpoints",
        "Tworzy endpoint. Przed pierwszym użyciem przeczytaj describe_format(endpoint).",
        {
            "service_id": _SERVICE_ID,
            "method": text("REST: GET, POST, PUT, PATCH, DELETE. SOAP: zawsze POST."),
            "path": text("REST: ścieżka z parametrami, np. /klienci/{id}. SOAP: nazwa operacji."),
            "spec": obj("Konfiguracja wg describe_format(endpoint)."),
        },
        ("method", "path", "spec"),
    ),
    _t(
        "update_endpoint",
        "PUT /api/endpoints/{endpoint_id}",
        "Zmienia endpoint. spec zastępuje całość, więc najpierw get_endpoint.",
        {
            "endpoint_id": _ENDPOINT_ID,
            "method": text(),
            "path": text(),
            "spec": obj("Pełna konfiguracja."),
        },
    ),
    _t(
        "delete_endpoint",
        "DELETE /api/endpoints/{endpoint_id}",
        "Usuwa endpoint. Nieodwracalne.",
        {"endpoint_id": _ENDPOINT_ID},
    ),
    _t(
        "set_endpoint_fault",
        "PUT /api/endpoints/{endpoint_id}/fault",
        "Awaria jednego endpointu, także wygenerowanego. mode=ok przywraca działanie.",
        {
            "endpoint_id": _ENDPOINT_ID,
            "mode": text("", *_MODES),
            "status": num(),
            "code": text(),
            "message": text(),
            "delay": _DELAY,
            "body": text("Własne ciało odpowiedzi (JSON jako tekst)."),
        },
        ("mode",),
    ),
    AgentTool(
        "call_mock",
        "systems",
        "Wywołuje mock jak testowana aplikacja. Służy do sprawdzenia, czy to, co powstało, działa.",
        {
            "kind": text("rest, soap albo connector (REST łącznika).", "rest", "soap", "connector"),
            "system": text("Klucz systemu (albo łącznika)."),
            "service": text("Klucz usługi."),
            "method": text("REST: metoda (domyślnie GET)."),
            "path": text("REST: ścieżka, np. /klienci/123."),
            "query": obj("Parametry zapytania."),
            "headers": obj("Nagłówki, np. auth."),
            "body": {"description": "REST: ciało JSON."},
            "xml": text("SOAP: koperta XML."),
        },
        ("kind", "system", "service"),
        handler=call_mock,
    ),
    AgentTool(
        "preview_definition",
        "systems",
        "Podgląd importu definicji bez zapisu: jaka paczka by powstała.",
        _DEFINITION,
        ("system",),
        handler=partial(import_definition, save=False),
    ),
    AgentTool(
        "import_definition",
        "systems",
        "Import OpenAPI, Swagger, WSDL albo AsyncAPI jako system. Uwaga: system o tym samym kluczu "
        "zostanie usunięty i utworzony od nowa.",
        {**_DEFINITION, "name": text("Nazwa systemu.")},
        ("system",),
        handler=partial(import_definition, save=True),
    ),
]
