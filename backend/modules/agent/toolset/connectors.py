"""Narzędzia: łączniki, mapping i poświadczenia."""

from functools import partial

from modules.agent.toolset.spec import AgentTool, api_tool, flag, items, num, obj, text

_t = partial(api_tool, "connectors")
_REF = text("Id albo klucz łącznika.")
_OP = text("Id operacji (z get_connector).")
_SIDE = text("", "zadanie", "odpowiedz")
_CONNECTOR = {
    "description": text(),
    "folder": text("Klucz foldera rodzaju connector."),
    "enabled": flag(),
    "mcp_enabled": flag("Wystaw łącznik jako serwer MCP."),
    "mcp_excluded": items(text(), "Wyłączone z MCP: service:{id}."),
    "exposed": obj(
        "Wystawiane usługi i operacje. description operacji: do czego służy, widoczne w MCP."
    ),
    "target": obj("Systemy docelowe, ich usługi i operacje."),
    "routes": items(obj(), "Połączenia operacji z mappingiem."),
    "timeout_ms": num(),
    "safer": obj(
        "Safer: {enabled, retry_interval_s, max_attempts}. Komunikat z tematu/kolejki, którego nie da się "
        "przekazać, bo system docelowy jest niedostępny (timeout, brak połączenia), czeka i jest ponawiany."
    ),
}
_CRED = text("Id poświadczenia.")
_SECRET = obj("Pola sekretu wg list_credential_kinds. Tylko wartości podane przez użytkownika.")

TOOLS: list[AgentTool] = [
    _t(
        "list_connectors",
        "GET /api/connectors",
        "Wszystkie łączniki z konfiguracją i ostrzeżeniami.",
    ),
    _t(
        "get_connector",
        "GET /api/connectors/{ref}",
        "Jeden łącznik z pełną konfiguracją.",
        {"ref": _REF},
    ),
    _t(
        "create_connector",
        "POST /api/connectors",
        "Tworzy łącznik. Przed pierwszym użyciem przeczytaj describe_format(connector).",
        {"name": text(), "slug": text("Klucz w adresie /connect/{łącznik}/..."), **_CONNECTOR},
        ("name",),
    ),
    _t(
        "update_connector",
        "PATCH /api/connectors/{ref}",
        "Zmienia łącznik. exposed, target i routes zastępują całość, więc najpierw get_connector.",
        {"ref": _REF, "name": text(), **_CONNECTOR},
    ),
    _t(
        "delete_connector",
        "DELETE /api/connectors/{ref}",
        "Usuwa łącznik. Nieodwracalne.",
        {"ref": _REF},
    ),
    _t(
        "duplicate_connector",
        "POST /api/connectors/{ref}/duplicate",
        "Kopia łącznika.",
        {"ref": _REF},
    ),
    _t(
        "list_connector_runs",
        "GET /api/connectors/{ref}/runs",
        "Przebiegi łącznika krok po kroku, od najnowszych.",
        {"ref": _REF, "operation": _OP, "only_errors": flag(), "limit": num()},
    ),
    _t(
        "list_connector_safer",
        "GET /api/connectors/{ref}/safer",
        "Komunikaty odłożone przez safera łącznika: pending (czekają na ponowienie) i failed (wyczerpane próby).",
        {"ref": _REF},
    ),
    _t(
        "retry_connector_safer",
        "POST /api/connectors/{ref}/safer/{entry_id}/retry",
        "Ponawia teraz odłożony komunikat łącznika.",
        {"ref": _REF, "entry_id": text("Id wpisu z list_connector_safer.")},
    ),
    _t(
        "delete_connector_safer",
        "DELETE /api/connectors/{ref}/safer/{entry_id}",
        "Usuwa odłożony komunikat łącznika. Komunikat przepada bezpowrotnie.",
        {"ref": _REF, "entry_id": text("Id wpisu z list_connector_safer.")},
    ),
    _t(
        "clear_connector_safer",
        "DELETE /api/connectors/{ref}/safer",
        "Usuwa odłożone komunikaty łącznika w stanie state (domyślnie failed). Nieodwracalne.",
        {"ref": _REF, "state": text("failed (domyślnie), pending albo puste = wszystkie.")},
    ),
    _t(
        "get_connector_contract",
        "GET /api/connectors/{ref}/contract",
        "Adresy operacji, które łącznik wystawia.",
        {"ref": _REF},
    ),
    _t(
        "get_mapping_plan",
        "GET /api/connectors/{ref}/mapping/{op_id}/{side}",
        "Pola źródła, schemat celu i reguły mappingu połączenia.",
        {
            "ref": _REF,
            "op_id": text("Id operacji wystawianej."),
            "side": text("", "zadanie", "odpowiedz", "blad"),
            "index": num("Dla side=blad: numer mapowania błędu."),
        },
    ),
    _t(
        "preview_connector_xslt",
        "POST /api/connectors/{ref}/xslt/{op_id}/{side}",
        "Wynik arkusza XSLT na przykładzie operacji, bez zapisu.",
        {
            "ref": _REF,
            "op_id": text("Id operacji wystawianej."),
            "side": _SIDE,
            "content": text("XSLT 1.0."),
        },
        ("content",),
    ),
    _t(
        "test_connector_target",
        "POST /api/connectors/{ref}/test-target/{op_id}",
        "Woła operację systemu docelowego bez mappingu. To prawdziwe wywołanie.",
        {
            "ref": _REF,
            "op_id": text("Id operacji docelowej."),
            "payload": {"description": "Ciało. Domyślnie przykład z operacji."},
            "path": obj(),
            "query": obj(),
        },
    ),
    _t(
        "test_connector_operation",
        "POST /api/connectors/{ref}/test/{op_id}",
        "Przepuszcza żądanie przez cały łącznik i pokazuje kroki. Woła prawdziwy system docelowy.",
        {
            "ref": _REF,
            "op_id": text("Id operacji wystawianej."),
            "body": {"description": "Ciało żądania."},
            "path": obj(),
            "query": obj(),
            "header": obj(),
        },
    ),
    _t(
        "list_transforms",
        "GET /api/mapping/transforms",
        "Transformacje dostępne w regułach mappingu.",
    ),
    _t(
        "preview_mapping",
        "POST /api/mapping/preview",
        "Wynik reguł mappingu na przykładowym wejściu i lista problemów.",
        {
            "rules": items(obj(), "Reguły wg describe_format(mapping)."),
            "input": obj("Kontekst, np. {request: {body: ...}}."),
            "target_schema": obj("JSON Schema celu (opcjonalnie)."),
        },
        ("rules", "input"),
    ),
    _t(
        "list_credentials",
        "GET /api/credentials",
        "Poświadczenia bez wartości sekretów.",
        {"q": text(), "kind": text()},
    ),
    _t("list_credential_kinds", "GET /api/credentials/kinds", "Rodzaje poświadczeń i ich pola."),
    _t(
        "create_credential",
        "POST /api/credentials",
        "Zapisuje poświadczenie (zaszyfrowane).",
        {
            "name": text(),
            "kind": text("Rodzaj z list_credential_kinds."),
            "secret": _SECRET,
            "meta": obj("Ustawienia jawne rodzaju."),
            "description": text(),
        },
        ("name", "kind", "secret"),
        secret=("secret",),
    ),
    _t(
        "update_credential",
        "PATCH /api/credentials/{cred_id}",
        "Zmienia nazwę albo opis poświadczenia.",
        {"cred_id": _CRED, "name": text(), "description": text()},
    ),
    _t(
        "rotate_credential",
        "PUT /api/credentials/{cred_id}/secret",
        "Zastępuje sekret albo ustawienia poświadczenia.",
        {"cred_id": _CRED, "secret": _SECRET, "meta": obj(), "kind": text()},
        secret=("secret",),
    ),
    _t(
        "delete_credential",
        "DELETE /api/credentials/{cred_id}",
        "Usuwa poświadczenie. Odmowa, gdy używa go łącznik.",
        {"cred_id": _CRED},
    ),
]
