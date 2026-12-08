/** folders: foldery jako kafelki takie jak inne elementy + wybór foldera dla zasobu. */

import { useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import {
  ChipsSelect,
  ConfirmDialog,
  Field,
  IconButton,
  Modal,
  TILE_FILL,
  Tile,
  type TintColor,
} from "../design_system";

registerMessages({
  "fd.add": "Nowy folder",
  "fd.name": "Nazwa foldera",
  "fd.color": "Kolor",
  "fd.none": "Bez folderu",
  "fd.pick": "Folder",
  "fd.edit": "Zmień folder",
  "fd.delete": "Usuń folder",
  "fd.deleteConfirm":
    "Usunąć folder? Jego podfoldery wskoczą na poziom wyżej, a zasoby z niego zostaną bez foldera.",
  "fd.all": "Wszystkie",
  "fd.rename": "Zapisz folder",
  "fd.up": "Poziom wyżej",
});

export type Folder = {
  id: string;
  kind: string;
  slug: string;
  parent: string;
  name: string;
  description: string;
  color: TintColor;
};

/** Plakiety kanałów: ten sam odcień w całej aplikacji. */
export const CHANNEL_TONE: Record<string, TintColor> = {
  rest: "green",
  soap: "violet",
  kafka: "blue",
  rabbit: "amber",
  webhook: "rose",
};

/** Lista folderów danego rodzaju; błąd jest komunikatem, nie cichą pustą listą. */
export function useFolders(kind: string) {
  const [folders, setFolders] = useState<Folder[]>([]);
  const [error, setError] = useState("");
  const reload = () =>
    void api<Folder[]>(`/api/folders?kind=${kind}`)
      .then((list) => {
        setFolders(list);
        setError("");
      })
      .catch((e: unknown) => {
        setFolders([]);
        setError(apiMessage(e));
      });
  useEffect(reload, [kind]);
  return { folders, reload, error };
}

/** Kafelek foldera otwierany kliknięciem; przyjmuje upuszczone zasoby i ma własne akcje. */
export function FolderTile(props: {
  folder: Folder;
  count: number;
  onOpen: () => void;
  onDropItem: () => void;
  onChanged: () => void;
  onError: (message: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [error, setError] = useState("");
  return (
    <>
      <Tile
        icon="folder"
        tone={props.folder.color}
        filled
        title={props.folder.name}
        subtitle={props.folder.slug}
        badge={String(props.count)}
        onClick={props.onOpen}
        onItemDrop={props.onDropItem}
        actions={
          <>
            <IconButton
              label={`${t("fd.edit")}: ${props.folder.name}`}
              icon="pencil"
              onClick={() => setEditing(true)}
            />
            <IconButton
              label={`${t("fd.delete")}: ${props.folder.name}`}
              icon="trash"
              variant="danger"
              onClick={() => setRemoving(true)}
            />
          </>
        }
      />
      {editing && (
        <FolderForm
          folder={props.folder}
          onClose={() => setEditing(false)}
          onSubmit={async (body) => {
            try {
              await api(`/api/folders/${props.folder.id}`, { method: "PUT", json: body });
            } catch (e) {
              setError(apiMessage(e));
              return;
            }
            setEditing(false);
            props.onChanged();
          }}
        />
      )}
      {removing && (
        <ConfirmDialog
          title={`${t("fd.delete")}: ${props.folder.name}`}
          message={t("fd.deleteConfirm")}
          onCancel={() => setRemoving(false)}
          onConfirm={() =>
            void api(`/api/folders/${props.folder.id}`, { method: "DELETE" })
              .then(() => {
                setRemoving(false);
                props.onChanged();
              })
              .catch((e: unknown) => props.onError(apiMessage(e)))
          }
        />
      )}
      {error && <p className="text-sm text-danger">{error}</p>}
    </>
  );
}

/** Kafeka prowadząca wyżej: klik i upuszczenie przenoszą do foldera nadrzędnego (albo na górę). */
export function FolderParentTile(props: { label: string; onUp: () => void; onDropItem: () => void }) {
  return (
    <Tile
      icon="folder"
      title={props.label}
      subtitle={t("fd.up")}
      onClick={props.onUp}
      onItemDrop={props.onDropItem}
    />
  );
}


/** Okno tworzenia albo zmiany foldera: nazwa i kolor z palety, błąd pokazany w oknie. */
export function FolderForm(props: {
  folder?: Folder;
  onClose: () => void;
  onSubmit: (body: { name: string; color: TintColor }) => Promise<void>;
}) {
  const [name, setName] = useState(props.folder?.name ?? "");
  const [color, setColor] = useState<TintColor>(props.folder?.color ?? "blue");
  const [error, setError] = useState("");
  return (
    <Modal
      title={props.folder ? t("fd.rename") : t("fd.add")}
      submitLabel={t("common.save")}
      onClose={props.onClose}
      onSubmit={() =>
        void props.onSubmit({ name, color }).catch((e: unknown) => setError(apiMessage(e)))
      }
    >
      <Field label={t("fd.name")} value={name} onChange={setName} />
      <ColorPicker value={color} onSelect={setColor} />
      {error && <p className="text-sm text-danger">{error}</p>}
    </Modal>
  );
}

const COLORS: TintColor[] = ["blue", "green", "amber", "violet", "rose"];

/** Wybór koloru: próbki w tym samym odcieniu tła co kafelek foldera. */
function ColorPicker(props: { value: TintColor; onSelect: (c: TintColor) => void }) {
  return (
    <div className="text-sm">
      <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-muted">
        {t("fd.color")}
      </span>
      <div className="flex flex-wrap gap-2" role="radiogroup" aria-label={t("fd.color")}>
        {COLORS.map((c) => (
          <button
            key={c}
            type="button"
            role="radio"
            aria-checked={props.value === c}
            onClick={() => props.onSelect(c)}
            className={`h-9 rounded-lg border border-line border-l-4 px-3 text-xs text-ink ${TILE_FILL[c]} ${TILE_BAR_CLASS[c]} ${
              props.value === c ? "ring-2 ring-accent" : ""
            }`}
          >
            {c}
          </button>
        ))}
      </div>
    </div>
  );
}

const TILE_BAR_CLASS: Record<TintColor, string> = {
  blue: "border-l-accent",
  green: "border-l-tint-green",
  amber: "border-l-tint-amber",
  violet: "border-l-tint-violet",
  rose: "border-l-tint-rose",
};

/** Ścieżka foldera po nazwach, np. „Bank / Oddział”. */
export function folderPath(folders: Folder[], folder: Folder): string {
  const parts = [folder.name];
  let current = folder;
  while (current.parent) {
    const parent = folders.find((f) => f.slug === current.parent);
    if (!parent) break;
    parts.unshift(parent.name);
    current = parent;
  }
  return parts.join(" / ");
}

/** Wybór foldera dla zasobu: „Bez folderu” plus foldery jego rodzaju (ścieżką po nazwach). */
export function FolderPicker(props: {
  folders: Folder[];
  value: string;
  onChange: (slug: string) => void;
}) {
  const current = props.folders.find((f) => f.slug === props.value);
  const labels = props.folders.map((f) => folderPath(props.folders, f));
  return (
    <ChipsSelect
      label={t("fd.pick")}
      options={[t("fd.none"), ...labels]}
      value={current ? folderPath(props.folders, current) : t("fd.none")}
      onSelect={(label) => {
        const index = labels.indexOf(label);
        props.onChange(index >= 0 ? props.folders[index].slug : "");
      }}
    />
  );
}

