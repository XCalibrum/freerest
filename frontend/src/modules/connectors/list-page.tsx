/** Lista łączników `/lacznik`: kafelki z folderami (jak systemy), okno „Dodaj łącznik”. */

import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, apiMessage } from "../../shared/api";
import { t } from "../../shared/i18n";
import { Badge, Button, EmptyState, ErrorNote, Field, Modal, Page, Tile, TileGrid } from "../design_system";
import { ConnectorTabs } from "../credentials";
import { FolderForm, FolderParentTile, FolderPicker, FolderTile, useFolders } from "../folders";
import { ImportModal } from "./import-modal";
import { type Connector } from "./types";
import "./messages";

/** „2 operacje · 2 połączone” pod nazwą kafelka. */
function summary(c: Connector): string {
  const ops = c.exposed.services.reduce((n, s) => n + s.operations.length, 0);
  return `${ops} ${t("conn.operations")} · ${c.routes.length} ${t("conn.routed")}`;
}

function RunBadge(props: { conn: Connector }) {
  const run = props.conn.last_run;
  return (
    <>
      {!props.conn.enabled && <Badge tone="amber">{t("conn.disabled")}</Badge>}
      {run ? (
        <Badge tone={run.status === "ok" ? "green" : "rose"}>{`${t("conn.lastRun")}: ${run.outcome}`}</Badge>
      ) : (
        <span className="text-xs text-muted">{t("conn.noRuns")}</span>
      )}
    </>
  );
}

function AddModal(props: { folder: string; onClose: () => void; onCreated: (slug: string) => void }) {
  const { folders } = useFolders("connector");
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [folder, setFolder] = useState(props.folder);
  const [error, setError] = useState("");
  const create = async () => {
    try {
      const conn = await api<Connector>("/api/connectors", { method: "POST", json: { name, slug, folder } });
      props.onCreated(conn.slug);
    } catch (e) {
      setError(apiMessage(e));
    }
  };
  return (
    <Modal title={t("conn.add")} submitLabel={t("conn.add")} onClose={props.onClose} onSubmit={() => void create()}>
      <Field label={t("conn.name")} value={name} onChange={setName} />
      <Field label={t("conn.slug")} value={slug} onChange={setSlug} />
      <FolderPicker folders={folders} value={folder} onChange={setFolder} />
      <p className="text-sm text-muted">{t("conn.addHint")}</p>
      {error && <ErrorNote label={error} />}
    </Modal>
  );
}

export function ConnectorsListPage() {
  const navigate = useNavigate();
  const [items, setItems] = useState<Connector[]>([]);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState(false);
  const [addingFolder, setAddingFolder] = useState(false);
  const [importing, setImporting] = useState(false);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [open, setOpen] = useState("");
  const [dragId, setDragId] = useState<string | null>(null);
  const { folders, reload, error: folderError } = useFolders("connector");
  const load = () =>
    void api<Connector[]>("/api/connectors")
      .then((list) => {
        setItems(list);
        setError("");
      })
      .catch((e: unknown) => setError(apiMessage(e)));
  useEffect(load, []);
  const place = async (target: string) => {
    const drag = items.find((c) => c.id === dragId);
    setDragId(null);
    if (!drag) return;
    try {
      await api(`/api/connectors/${drag.slug}`, { method: "PATCH", json: { folder: target } });
      load();
    } catch (e) {
      setError(apiMessage(e));
    }
  };
  const openFolder = folders.find((f) => f.slug === open) ?? null;
  const shownFolders = folders.filter((f) => f.parent === open);
  const shown = items.filter((c) => c.folder === open);
  const counts: Record<string, number> = {};
  for (const c of items) if (c.folder) counts[c.folder] = (counts[c.folder] ?? 0) + 1;
  const note = error || folderError;
  return (
    <Page
      title={openFolder?.name}
      actions={
        <>
          <Button variant="primary" icon="plus" onClick={() => setAdding(true)}>
            {t("conn.add")}
          </Button>
          <Button icon="download" onClick={() => setImporting(true)}>
            {t("conn.import")}
          </Button>
          <Button icon="folder" onClick={() => setAddingFolder(true)}>
            {t("fd.add")}
          </Button>
        </>
      }
    >
      <ConnectorTabs />
      {note && <ErrorNote label={note} onRetry={load} />}
      {warnings.map((w) => (
        <p key={w} role="status" className="mb-3 text-sm text-danger">
          {w}
        </p>
      ))}
      {shownFolders.length === 0 && shown.length === 0 && !openFolder ? (
        <EmptyState label={t("conn.empty")} icon="connector" />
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
              onChanged={() => {
                reload();
                load();
              }}
              onError={setError}
            />
          ))}
          {shown.map((c) => (
            <Tile
              key={c.id}
              to={`/lacznik/${c.slug}`}
              title={c.name}
              subtitle={summary(c)}
              icon="connector"
              meta={<RunBadge conn={c} />}
              tone={folders.find((f) => f.slug === c.folder)?.color ?? "neutral"}
              draggable
              onItemDragStart={() => setDragId(c.id)}
              onItemDragEnd={() => setDragId(null)}
            />
          ))}
        </TileGrid>
      )}
      {adding && <AddModal folder={open} onClose={() => setAdding(false)} onCreated={(slug) => navigate(`/lacznik/${slug}`)} />}
      {importing && (
        <ImportModal
          onClose={() => setImporting(false)}
          onImported={(out) => {
            setImporting(false);
            // z ostrzeżeniami zostajemy na liście, żeby było je widać
            if (out.warnings.length === 0) navigate(`/lacznik/${out.slug}`);
            else {
              setWarnings(out.warnings);
              load();
            }
          }}
        />
      )}
      {addingFolder && (
        <FolderForm
          onClose={() => setAddingFolder(false)}
          onSubmit={async (body) => {
            await api("/api/folders", { method: "POST", json: { kind: "connector", ...body, parent: open } });
            setAddingFolder(false);
            reload();
          }}
        />
      )}
    </Page>
  );
}
