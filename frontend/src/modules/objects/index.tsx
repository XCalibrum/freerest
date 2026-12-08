/** objects: definicje obiektów (kafelki, formularz jako podwidok) i magazyn rekordów. */

import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, apiMessage } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import { Button, EmptyState, ErrorNote, Field, Modal, Page, Tile, TileGrid } from "../design_system";
import { FolderForm, FolderParentTile, FolderTile, useFolders } from "../folders";

registerMessages({
  "objects.title": "Obiekty",
  "objects.add": "Dodaj obiekt",
  "objects.search": "Szukaj obiektu po kluczu lub nazwie",
  "objects.more": "Pokaż więcej",
  "objects.name": "Etykieta",
  "objects.apiKey": "Apikey",
  "objects.description": "Opis",
  "objects.fields": "Pola",
  "objects.addField": "Dodaj pole",
  "objects.fieldLabel": "Etykieta pola",
  "objects.fieldType": "Typ",
  "objects.required": "Wymagane",
  "objects.uniqueField": "Unikalne",
  "objects.maskedField": "Maskowane",
  "objects.options": "Opcje (po przecinku)",
  "objects.reference": "Referencja do obiektu",
  "objects.referenceHits": "Pasujące obiekty",
  "objects.save": "Zapisz",
  "objects.edit": "Edytuj",
  "objects.records": "Rekordy",
  "objects.addRecord": "Dodaj rekord",
  "objects.showRecords": "Pokaż rekordy",
  "objects.editRecord": "Edytuj rekord",
  "objects.deleteObject": "Usuń obiekt",
  "objects.deleteRecord": "Usuń rekord",
  "objects.deleteConfirm": "Usunąć obiekt wraz z rekordami oraz wygenerowanymi usługami?",
  "objects.detach": "Odłącz od systemu",
  "objects.detachConfirm": "Odłączyć obiekt od tego systemu? Jego rekordy zostają.",
  "objects.systems": "Systemy",
  "objects.interfaces": "Udostępnione interfejsy",
  "objects.openPreview": "Podgląd",
  "objects.openTester": "Podgląd i tester",
  "objects.restTitle": "REST API (CRUD)",
  "objects.soapTitle": "SOAP API (CRUD)",
  "objects.topicTitle": "Temat",
  "objects.queueTitle": "Kolejka (exchange + kolejka)",
  "objects.exchange": "Exchange",
  "objects.queue": "Kolejka",
  "objects.routingKey": "Routing key",
  "objects.settings": "Konfiguracja",
  "objects.editField": "Edytuj pole",
  "objects.deleteField": "Usuń pole",
  "objects.deleteFieldConfirm": "Usunąć pole? Jego klucza nie da się potem użyć ponownie.",
  "objects.keyTaken": "Pole o tym kluczu już istnieje.",
  "objects.fieldsSummary": "pola",
  "objects.noFields": "brak",
  "objects.rulesBadge": "reguły",
  "objects.type.text": "tekst",
  "objects.type.number": "liczba",
  "objects.type.boolean": "tak/nie",
  "objects.type.date": "data",
  "objects.type.choice": "picklista",
  "objects.type.reference": "referencja",
  "objects.type.json": "json",
  "objects.openList": "otwarta",
  "objects.otherValue": "albo inna wartość",
  "objects.idField": "Identyfikator w adresie",
  "objects.fieldCol": "Pole",
  "objects.idInternal": "id (wewnętrzne)",
  "objects.idBadge": "identyfikator",
  "objects.searchable": "Wyszukiwane w adresie",
  "objects.searchBadge": "szukane",
  "objects.searchUrl": "wyszukiwanie",
  "objects.idIs": "{id} to pole",
  "objects.topic": "Temat",
  "objects.events": "Zdarzenia",
  "objects.publish": "publikuj",
  "objects.consume": "czytaj",
});

export type FieldDef = {
  key: string;
  label: string;
  type: string;
  required: boolean;
  unique: boolean;
  masked: boolean;
  /** wartość pola wchodzi w złożony identyfikator mocków CRUD: /{obiekt}/{kod}/{nazwa} */
  searchable?: boolean;
  options?: string[];
  /** picklista zamknięta (domyślnie): tylko klucze z listy */
  restricted?: boolean;
  reference?: string;
  /** nazwa, pod którą obiekt docelowy widzi rekordy tego obiektu; puste = klucz obiektu */
  reverse_name?: string;
  rules?: FieldRules;
};
/** Reguły walidacji pola: liczby (min/max), tekst (długość, wzorzec) i jeden komunikat z bindingami. */
export type FieldRules = {
  min?: number;
  max?: number;
  min_length?: number;
  max_length?: number;
  pattern?: string;
  message?: string;
};
export type ObjectDef = {
  id: string;
  key: string;
  name: string;
  description: string;
  folder: string;
  systems: string[];
  fields: FieldDef[];
  /** pole, po którym mocki CRUD szukają rekordu w `/{obiekt}/{id}`; puste = wewnętrzne id */
  id_field?: string;
  /** relacje dokładane do rekordu w komunikatach tematów i kolejek par */
  publish_expand?: string[];
};

const PAGE = 60;

export function ObjectsListPage() {
  const [defs, setDefs] = useState<ObjectDef[]>([]);
  const navigate = useNavigate();
  const { folders, reload } = useFolders("object");
  const [error, setError] = useState("");
  const [addingFolder, setAddingFolder] = useState(false);
  const [open, setOpen] = useState("");
  const [dragId, setDragId] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [more, setMore] = useState(false);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [adding, setAdding] = useState(false);
  const [newName, setNewName] = useState("");
  const [newDescription, setNewDescription] = useState("");
  const create = async () => {
    try {
      const saved = await api<ObjectDef>("/api/objects", {
        method: "POST",
        json: { key: newName, name: newName, description: newDescription, folder: open, fields: [] },
      });
      setError("");
      navigate(`/obiekty/${saved.key}`);
    } catch (e) {
      setError(apiMessage(e));
    }
  };
  // obiektów mogą być tysiące: serwer daje porcję z bieżącego folderu (albo wyniki szukania), liczniki osobno
  const fetchPage = (offset: number) => {
    const params = new URLSearchParams({ offset: String(offset), limit: String(PAGE + 1) });
    if (q) params.set("q", q);
    else params.set("folder", open);
    void api<ObjectDef[]>(`/api/objects?${params.toString()}`)
      .then((rows) => {
        setDefs((prev) => [...(offset ? prev : []), ...rows.slice(0, PAGE)]);
        setMore(rows.length > PAGE);
      })
      .catch((e: unknown) => setError(apiMessage(e)));
    void api<Record<string, number>>("/api/objects/folder-counts")
      .then((c) => setCounts(c && typeof c === "object" && !Array.isArray(c) ? c : {}))
      .catch(() => setCounts({}));
  };
  const load = () => fetchPage(0);
  useEffect(() => {
    const timer = setTimeout(load, q ? 250 : 0);
    return () => clearTimeout(timer);
  }, [open, q]);
  const refresh = () => {
    load();
    reload();
  };
  const openFolder = folders.find((f) => f.slug === open) ?? null;
  const shownFolders = q ? [] : folders.filter((f) => f.parent === open);
  const shown = defs;
  const drag = defs.find((d) => d.id === dragId) ?? null;
  // upuszczenie obiektu na kafelku foldera albo na „poziom wyżej”
  const place = async (target: string) => {
    if (!drag) return;
    try {
      await api(`/api/objects/${drag.id}`, { method: "PUT", json: { folder: target } });
      setError("");
      load();
    } catch (e) {
      setError(apiMessage(e));
    }
    setDragId(null);
  };
  return (
    <Page
      title={openFolder?.name}
      actions={
        <>
          <Button variant="primary" icon="plus" onClick={() => setAdding(true)}>
            {t("objects.add")}
          </Button>
          <Button icon="folder" onClick={() => setAddingFolder(true)}>
            {t("fd.add")}
          </Button>
        </>
      }
    >
      {error && <ErrorNote label={error} onRetry={refresh} />}
      <div className="mb-4 max-w-md">
        <Field label={t("objects.search")} value={q} onChange={setQ} />
      </div>
      {shownFolders.length === 0 && shown.length === 0 && !openFolder ? (
        <EmptyState label={t("common.empty")} icon="objects" />
      ) : (
        <TileGrid>
          {openFolder && (
            <FolderParentTile
              label={folders.find((f) => f.slug === openFolder.parent)?.name ?? t("fd.all")}
              onUp={() => setOpen(openFolder.parent)}
              onDropItem={() => void place(openFolder.parent)}
            />
          )}
          {shownFolders.map((f) => (
            <FolderTile
              key={f.id}
              folder={f}
              count={counts[f.slug] ?? 0}
              onOpen={() => setOpen(f.slug)}
              onDropItem={() => void place(f.slug)}
              onChanged={refresh}
              onError={setError}
            />
          ))}
          {shown.map((d) => (
            <Tile
              key={d.id}
              to={`/obiekty/${d.key}`}
              title={`${d.name} (${d.key})`}
              badge={d.systems.length > 0 ? d.systems.join(", ") : undefined}
              subtitle={`${t("objects.fieldsSummary")}: ${d.fields.map((f) => f.label || f.key).join(", ") || t("objects.noFields")}`}
              icon="objects"
              tone={folders.find((f) => f.slug === d.folder)?.color ?? "neutral"}
              draggable
              onItemDragStart={() => setDragId(d.id)}
              onItemDragEnd={() => setDragId(null)}
            />
          ))}
        </TileGrid>
      )}
      {more && (
        <div className="mt-3">
          <Button variant="ghost" onClick={() => fetchPage(defs.length)}>
            {t("objects.more")}
          </Button>
        </div>
      )}
      {adding && (
        <Modal
          title={t("objects.add")}
          submitLabel={t("objects.add")}
          onClose={() => setAdding(false)}
          onSubmit={() => void create()}
        >
          <Field label={t("objects.name")} value={newName} onChange={setNewName} />
          <Field label={t("objects.description")} value={newDescription} onChange={setNewDescription} />
          {error && <p className="text-sm text-danger">{error}</p>}
        </Modal>
      )}
      {addingFolder && (
        <FolderForm
          onClose={() => setAddingFolder(false)}
          onSubmit={async (body) => {
            await api("/api/folders", {
              method: "POST",
              json: { kind: "object", ...body, parent: open },
            });
            setAddingFolder(false);
            reload();
          }}
        />
      )}
    </Page>
  );
}

export { ObjectDetailPage } from "./object-page";
export { ObjectFormPage } from "./form-page";
export { ObjectRecordsPage } from "./records-page";
