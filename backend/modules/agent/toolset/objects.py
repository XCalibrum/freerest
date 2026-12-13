"""Narzędzia: definicje obiektów, relacje i rekordy."""

from functools import partial

from modules.agent.toolset.local import create_records, list_records
from modules.agent.toolset.spec import AgentTool, api_tool, items, num, obj, text

_t = partial(api_tool, "objects")
_OBJECT = text("Id albo klucz obiektu.")
_FIELDS = items(
    obj(),
    "Pola wg describe_format(object). Przy zmianie to pełna lista: pominięte pole znika.",
)
_EXPAND = items(text(), "Relacje dokładane do komunikatów na tematach i kolejkach.")

TOOLS: list[AgentTool] = [
    _t(
        "list_objects",
        "GET /api/objects",
        "Definicje obiektów z polami.",
        {
            "q": text("Szukany fragment nazwy."),
            "system": text("Tylko obiekty tego systemu."),
            "folder": text(),
            "limit": num(),
            "offset": num(),
        },
    ),
    _t("get_object", "GET /api/objects/{object_id}", "Jeden obiekt.", {"object_id": _OBJECT}),
    _t(
        "create_object",
        "POST /api/objects",
        "Tworzy obiekt (typ danych z polami). Z systems od razu wystawia REST, SOAP, temat i kolejkę. "
        "Obiekt wskazywany polem reference musi już istnieć.",
        {
            "name": text(),
            "key": text("Klucz w adresach. Pusty = z nazwy."),
            "description": text(),
            "fields": _FIELDS,
            "systems": items(text(), "Klucze systemów, do których przypiąć obiekt."),
            "folder": text("Klucz foldera rodzaju object."),
            "publish_expand": _EXPAND,
        },
        ("name", "fields"),
    ),
    _t(
        "update_object",
        "PUT /api/objects/{object_id}",
        "Zmienia obiekt. Najpierw get_object, bo fields to pełna lista.",
        {
            "object_id": _OBJECT,
            "name": text(),
            "description": text(),
            "fields": _FIELDS,
            "systems": items(text(), "Pełna lista systemów obiektu."),
            "id_field": text(
                "Pole, po którym mocki szukają rekordu w adresie. Puste = wewnętrzne id."
            ),
            "folder": text(),
            "publish_expand": _EXPAND,
        },
    ),
    _t(
        "rename_object_field",
        "POST /api/objects/{object_id}/fields/{field_key}/rename",
        "Zmienia klucz pola razem z danymi w rekordach.",
        {
            "object_id": _OBJECT,
            "field_key": text("Dotychczasowy klucz."),
            "key": text("Nowy klucz."),
        },
        ("key",),
    ),
    _t(
        "delete_object",
        "DELETE /api/objects/{object_id}",
        "Usuwa obiekt i wszystko, co z niego wygenerowano. Nieodwracalne.",
        {"object_id": _OBJECT},
    ),
    _t(
        "get_object_relations",
        "GET /api/objects/{object_id}/relations",
        "Relacje obiektu do przodu i wsteczne.",
        {"object_id": _OBJECT},
    ),
    _t(
        "get_object_exposure",
        "GET /api/objects/{object_id}/exposure",
        "Gdzie obiekt jest wystawiony: usługi i kanały per system.",
        {"object_id": _OBJECT, "system": text()},
    ),
    AgentTool(
        "list_records",
        "objects",
        "Rekordy obiektu. filters to dosłowne wartości pól, q szuka fragmentu tekstu.",
        {
            "object_key": text(),
            "filters": obj("Pole → wartość."),
            "q": text(),
            "expand": text("Relacje do rozwinięcia, np. client,items.product."),
            "limit": num(),
            "offset": num(),
        },
        ("object_key",),
        handler=list_records,
    ),
    _t(
        "get_record",
        "GET /api/objects/records/{record_id}",
        "Jeden rekord.",
        {"record_id": text(), "expand": text()},
    ),
    AgentTool(
        "create_records",
        "objects",
        "Dodaje rekordy: z listy albo z załącznika rozmowy (tablica JSON albo CSV z nagłówkiem). "
        "Zwraca liczbę dodanych i błędy odrzuconych.",
        {
            "object_key": text(),
            "records": items(obj(), "Rekordy: klucz pola → wartość. Pole reference = id rekordu."),
            "file": text("Nazwa załącznika .json albo .csv."),
            "columns": obj("Dla pliku: kolumna → klucz pola. Bez tego nazwy muszą być takie same."),
        },
        ("object_key",),
        handler=create_records,
    ),
    _t(
        "update_record",
        "PATCH /api/objects/records/{record_id}",
        "Zmienia podane pola rekordu.",
        {"record_id": text(), "data": obj("Klucz pola → nowa wartość.")},
        ("data",),
        body="data",
    ),
    _t(
        "delete_record",
        "DELETE /api/objects/records/{record_id}",
        "Usuwa rekord.",
        {"record_id": text()},
    ),
]
