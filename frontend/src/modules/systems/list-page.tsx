/** Wykaz systemów: kafelki, foldery z przeciąganiem, okno tworzenia. */

import { useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { t } from "../../shared/i18n";
import { Badge, Button, EmptyState, ErrorNote, Field, Modal, Page, Tile, TileGrid } from "../design_system";
import { FolderForm, FolderParentTile, FolderPicker, FolderTile, useFolders } from "../folders";
import { type SystemDef } from ".";

export function SystemsListPage() {
  const [systems, setSystems] = useState<SystemDef[]>([]);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState(false);
  const [addingFolder, setAddingFolder] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [folder, setFolder] = useState("");
  const { folders, reload, error: folderError } = useFolders("system");
  const [open, setOpen] = useState("");
  const [dragId, setDragId] = useState<string | null>(null);
  const load = () =>
    void api<SystemDef[]>("/api/systems")
      .then((list) => {
        setSystems(list);
        setError("");
      })
      .catch((e: unknown) => setError(apiMessage(e)));
  useEffect(load, []);
  const refresh = () => {
    load();
    reload();
  };
  const create = async () => {
    try {
      await api("/api/systems", { method: "POST", json: { name, description, folder } });
    } catch (e) {
      setError(apiMessage(e));
      return;
    }
    setName("");
    setDescription("");
    setFolder("");
    setAdding(false);
    refresh();
  };
  const openFolder = folders.find((f) => f.slug === open) ?? null;
  const shownFolders = folders.filter((f) => f.parent === open);
  const shown = systems.filter((s) => s.folder === open);
  const counts: Record<string, number> = {};
  for (const s of systems) if (s.folder) counts[s.folder] = (counts[s.folder] ?? 0) + 1;
  const drag = systems.find((s) => s.id === dragId) ?? null;
  // upuszczenie systemu na kafelku foldera albo na „poziom wyżej”
  const place = async (target: string) => {
    if (!drag) return;
    try {
      await api(`/api/systems/${drag.slug}`, { method: "PUT", json: { folder: target } });
      setError("");
      load();
    } catch (e) {
      setError(apiMessage(e));
    }
    setDragId(null);
  };
  const note = error || folderError;
  return (
    <Page
      title={openFolder?.name}
      actions={
        <>
          <Button
            variant="primary"
            icon="plus"
            onClick={() => {
              setFolder(open);
              setAdding(true);
            }}
          >
            {t("sys.add")}
          </Button>
          <Button icon="folder" onClick={() => setAddingFolder(true)}>
            {t("fd.add")}
          </Button>
        </>
      }
    >
      {note && <ErrorNote label={note} onRetry={refresh} />}
      {shownFolders.length === 0 && shown.length === 0 && !openFolder ? (
        <EmptyState label={t("common.empty")} icon="systems" />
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
          {shown.map((s) => (
            <Tile
              key={s.id}
              to={`/systemy/${s.slug}`}
              title={s.name}
              subtitle={s.description || s.slug}
              icon="systems"
              meta={<SystemSummary summary={s.summary} />}
              tone={folders.find((f) => f.slug === s.folder)?.color ?? "neutral"}
              draggable
              onItemDragStart={() => setDragId(s.id)}
              onItemDragEnd={() => setDragId(null)}
            />
          ))}
        </TileGrid>
      )}
      {adding && (
        <Modal
          title={t("sys.add")}
          submitLabel={t("sys.add")}
          onClose={() => setAdding(false)}
          onSubmit={() => void create()}
        >
          <Field label={t("sys.name")} value={name} onChange={setName} />
          <Field label={t("sys.description")} value={description} onChange={setDescription} />
          <FolderPicker folders={folders} value={folder} onChange={setFolder} />
          {error && <p className="text-sm text-danger">{error}</p>}
        </Modal>
      )}
      {addingFolder && (
        <FolderForm
          onClose={() => setAddingFolder(false)}
          onSubmit={async (body) => {
            await api("/api/folders", {
              method: "POST",
              json: { kind: "system", ...body, parent: open },
            });
            setAddingFolder(false);
            reload();
          }}
        />
      )}
    </Page>
  );
}

/** Podsumowanie na kafelku: ile endpointów REST, operacji SOAP, tematów i kolejek wystawia system. */
function SystemSummary(props: { summary: SystemDef["summary"] }) {
  const sum = props.summary;
  if (!sum) return null;
  const items = [
    ["REST", sum.rest, "blue"],
    ["SOAP", sum.soap, "violet"],
    [t("sys.sumTopics"), sum.kafka, "green"],
    [t("sys.sumQueues"), sum.rabbit, "amber"],
  ] as const;
  const shown = items.filter(([, n]) => n > 0);
  if (shown.length === 0) return <span className="text-xs text-muted">{t("sys.sumEmpty")}</span>;
  return (
    <>
      {shown.map(([label, n, tone]) => (
        <Badge key={label} tone={tone}>
          {label} {n}
        </Badge>
      ))}
    </>
  );
}
