/** generators: okno wyboru rekordów obiektu, które generator wyśle (kolejność kliknięć = kolejność wysyłki). */

import { useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import { Button, EmptyState, Field, Modal, Table, TRow } from "../design_system";
import type { FieldDef } from "../objects";

registerMessages({
  "gen.pick.title": "Rekordy do wysłania",
  "gen.pick.search": "Szukaj rekordu",
  "gen.pick.record": "Rekord",
  "gen.pick.send": "Wyślij",
  "gen.pick.all": "Zaznacz widoczne",
  "gen.pick.none": "Wyczyść",
  "gen.pick.empty": "Obiekt nie ma rekordów.",
  "gen.pick.preview": "Podgląd payloadu rekordu",
  "gen.pick.use": "Użyj wybranych",
  "gen.pick.selected": "Wybrane: {{n}} (wysyłane po kolei, w kółko)",
});

export type PickedRecord = { id: string; data: Record<string, unknown> };

function short(v: unknown): string {
  if (v === null || v === undefined || v === "") return "·";
  const text = typeof v === "object" ? JSON.stringify(v) : String(v);
  return text.length > 40 ? `${text.slice(0, 39)}…` : text;
}

/** Krótki opis rekordu w wierszu: pierwsze pola z etykietami. */
function summary(rec: PickedRecord, fields: FieldDef[]): string {
  const shown = fields.filter((f) => !f.masked).slice(0, 4);
  const keys = shown.length ? shown.map((f) => f.key) : Object.keys(rec.data).slice(0, 4);
  return keys.map((k) => `${shown.find((f) => f.key === k)?.label || k}: ${short(rec.data[k])}`).join(" · ");
}

export function RecordPicker(props: {
  objectKey: string;
  fields: FieldDef[];
  selected: string[];
  onClose: () => void;
  onPick: (ids: string[]) => void;
}) {
  const [rows, setRows] = useState<PickedRecord[]>([]);
  const [q, setQ] = useState("");
  const [draft, setDraft] = useState<string[]>(props.selected);
  const [focus, setFocus] = useState<string>(props.selected[0] ?? "");
  const [error, setError] = useState("");

  useEffect(() => {
    const id = window.setTimeout(
      () =>
        void api<PickedRecord[]>(
          `/api/objects/${props.objectKey}/records?limit=200&q=${encodeURIComponent(q)}`,
        )
          .then((r) => {
            setRows(r);
            setError("");
          })
          .catch((e) => setError(apiMessage(e))),
      q ? 200 : 0,
    );
    return () => window.clearTimeout(id);
  }, [props.objectKey, q]);

  const toggle = (id: string) => {
    setFocus(id);
    setDraft((d) => (d.includes(id) ? d.filter((x) => x !== id) : [...d, id]));
  };
  const preview = rows.find((r) => r.id === focus);

  return (
    <Modal
      title={t("gen.pick.title")}
      wide
      onClose={props.onClose}
      onSubmit={() => props.onPick(draft)}
      submitLabel={t("gen.pick.use")}
    >
      <Field label={t("gen.pick.search")} value={q} onChange={setQ} />
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
        <span>{t("gen.pick.selected").replace("{{n}}", String(draft.length))}</span>
        <span className="flex gap-1">
          <Button
            variant="ghost"
            onClick={() => setDraft((d) => [...d, ...rows.map((r) => r.id).filter((id) => !d.includes(id))])}
          >
            {t("gen.pick.all")}
          </Button>
          <Button variant="ghost" onClick={() => setDraft([])}>
            {t("gen.pick.none")}
          </Button>
        </span>
      </div>
      {error && <p className="text-sm text-danger">{error}</p>}
      {rows.length === 0 && !error ? (
        <EmptyState label={t("gen.pick.empty")} />
      ) : (
        <div className="max-h-72 overflow-auto rounded-lg border border-line">
          <Table head={[t("gen.pick.record"), t("gen.pick.send")]}>
            {rows.map((r) => {
              const order = draft.indexOf(r.id);
              return (
                <TRow
                  key={r.id}
                  onClick={() => toggle(r.id)}
                  cells={[
                    <span className={`block truncate ${focus === r.id ? "text-accent" : ""}`}>
                      {summary(r, props.fields)}
                    </span>,
                    <span className="flex items-center justify-end gap-2" onClick={(e) => e.stopPropagation()}>
                      {order >= 0 && <span className="text-xs text-muted">#{order + 1}</span>}
                      <input
                        type="checkbox"
                        aria-label={summary(r, props.fields)}
                        checked={order >= 0}
                        onChange={() => toggle(r.id)}
                        className="h-4 w-4 accent-[rgb(var(--c-accent))]"
                      />
                    </span>,
                  ]}
                />
              );
            })}
          </Table>
        </div>
      )}
      {preview && (
        <div>
          <p className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">{t("gen.pick.preview")}</p>
          <pre className="max-h-48 overflow-auto rounded-lg border border-line bg-raised/40 p-2 text-xs">
            {JSON.stringify({ id: preview.id, ...preview.data }, null, 2)}
          </pre>
        </div>
      )}
    </Modal>
  );
}
