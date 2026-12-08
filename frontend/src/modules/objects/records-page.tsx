/** Rekordy obiektu jako osobny podwidok: tabela stronicowana z serwera (kolumny = pola obiektu),
 * dodawanie i edycja w oknie, błędy walidacji podświetlone per pole.
 * Definicja obiektu i jej interfejsy są na ekranie obiektu — tu tylko dane. */

import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { ApiError, api, apiMessage } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import {
  Button,
  Card,
  ChipsSelect,
  ConfirmDialog,
  EmptyState,
  ErrorNote,
  Field,
  IconButton,
  LookupField,
  type LookupOption,
  Modal,
  Page,
  SwitchField,
  Table,
  ToggleList,
  TRow,
} from "../design_system";
import type { FieldDef, ObjectDef } from ".";
import { describeRelation, useRelations } from "./relations";

registerMessages({
  "rec.prev": "Poprzednie",
  "rec.next": "Następne",
  "rec.page": "Strona",
  "rec.yes": "Tak",
  "rec.no": "Nie",
  "rec.deleteConfirm": "Usunąć rekord? Tej operacji nie da się cofnąć.",
  "rec.expand": "Pokaż relacje",
});

type RecordItem = { id: string; data: Record<string, unknown> };

const PAGE = 50;

/** Wartość rekordu w komórce tabeli: puste jako kropka, tak/nie jako słowa, obiekty i tablice jako JSON. */
function showValue(v: unknown) {
  if (v === null || v === undefined || v === "") return <span className="text-muted">·</span>;
  if (typeof v === "boolean") return v ? t("rec.yes") : t("rec.no");
  if (typeof v === "object") return <code className="break-all">{JSON.stringify(v)}</code>;
  return String(v);
}

/** Rekord dociągnięty przez `expand` w komórce: pierwsza jawna wartość (albo id), lista jako liczba i etykiety. */
function relatedLabel(rec: unknown): string {
  if (!rec || typeof rec !== "object") return "";
  const entries = Object.entries(rec as Record<string, unknown>);
  const shown = entries.find(([k, v]) => k !== "id" && (typeof v === "string" || typeof v === "number") && v !== "");
  return String(shown?.[1] ?? (rec as { id?: unknown }).id ?? "");
}

function showRelated(v: unknown) {
  if (Array.isArray(v)) {
    if (!v.length) return <span className="text-muted">0</span>;
    const labels = v.slice(0, 3).map(relatedLabel).join(", ");
    return (
      <span title={v.map(relatedLabel).join(", ")}>
        {v.length}: {labels}
        {v.length > 3 ? "…" : ""}
      </span>
    );
  }
  if (v && typeof v === "object") return <span title={(v as { id?: string }).id}>{relatedLabel(v)}</span>;
  return showValue(v);
}

/** Błędy serwera na części: te wskazujące konkretne pole (klucz → komunikat) i reszta.
 * Backend pisze `pole „Etykieta” …` (walidacja) albo `pola „Etykieta” …` (wartość zajęta). */
function splitFieldErrors(def: ObjectDef, e: unknown) {
  const texts = e instanceof ApiError && e.issues.length ? e.issues : [apiMessage(e)];
  const fields: Record<string, string> = {};
  const rest: string[] = [];
  for (const text of texts) {
    const name = text.match(/pole[ar]? „([^”]+)”/)?.[1];
    const field = name ? def.fields.find((f) => f.label === name || f.key === name) : undefined;
    if (field && !fields[field.key]) fields[field.key] = text;
    else rest.push(text);
  }
  return { fields, rest };
}

/** Etykieta rekordu dla człowieka: pole-identyfikator i pola wyszukiwane, a bez nich pierwsze jawne pole tekstowe;
 * gdy wszystkie puste — wewnętrzne id. Id idzie do podpowiedzi, kiedy etykieta jest czym innym. */
function recordOption(def: ObjectDef | null, r: RecordItem): LookupOption {
  const visible = (def?.fields ?? []).filter((f) => !f.masked);
  const keys = [
    ...(def?.id_field ? [def.id_field] : []),
    ...visible.filter((f) => f.searchable && f.key !== def?.id_field).map((f) => f.key),
  ];
  if (!keys.length) {
    const first = visible.find((f) => f.type === "text") ?? visible[0];
    if (first) keys.push(first.key);
  }
  const parts = keys.map((k) => r.data[k]).filter((v) => v !== undefined && v !== null && v !== "");
  const label = parts.map(String).join(" · ");
  return label ? { value: r.id, label, hint: r.id } : { value: r.id, label: r.id };
}

/** Referencja do innego obiektu: lookup po jego rekordach (szukanie fragmentu tekstu po stronie serwera),
 * zapisuje id rekordu. Definicja wskazanego obiektu daje etykiety rekordów. */
function ReferenceField(props: {
  field: FieldDef;
  value: string;
  onChange: (value: string) => void;
  error?: string;
}) {
  const ref = props.field.reference ?? "";
  const [refDef, setRefDef] = useState<ObjectDef | null>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    void api<ObjectDef>(`/api/objects/${ref}`)
      .then(setRefDef)
      .catch(() => setRefDef(null))
      .finally(() => setReady(true));
  }, [ref]);
  if (!ready) return null;
  const search = (q: string) =>
    api<RecordItem[]>(`/api/objects/${ref}/records?limit=20&q=${encodeURIComponent(q)}`).then((rows) =>
      rows.map((r) => recordOption(refDef, r)),
    );
  const resolve = (id: string) =>
    api<RecordItem>(`/api/objects/records/${id}`).then((r) => recordOption(refDef, r));
  return (
    <LookupField
      label={`${props.field.label || props.field.key} → ${refDef?.name ?? ref}`}
      value={props.value}
      onChange={props.onChange}
      search={search}
      resolve={resolve}
      error={props.error}
    />
  );
}

/** Pola rekordu: tekst, liczba, data, wybór, referencja i przełącznik — wspólne dla dodawania i edycji.
 * `errors` to komunikaty walidacji per klucz pola: pole z błędem ma czerwoną ramkę i tekst pod sobą. */
function RecordFields(props: {
  def: ObjectDef;
  values: Record<string, string>;
  onChange: (key: string, value: string) => void;
  errors: Record<string, string>;
}) {
  return (
    <div className="grid gap-3">
      {props.def.fields.map((f) =>
        f.type === "boolean" ? (
          <SwitchField
            key={f.key}
            label={f.label || f.key}
            checked={props.values[f.key] === "true"}
            onChange={(v) => props.onChange(f.key, v ? "true" : "false")}
            error={props.errors[f.key]}
          />
        ) : f.type === "reference" ? (
          <ReferenceField
            key={f.key}
            field={f}
            value={props.values[f.key] ?? ""}
            onChange={(v) => props.onChange(f.key, v)}
            error={props.errors[f.key]}
          />
        ) : f.type === "choice" ? (
          <div key={f.key} className="grid gap-1">
            <ChipsSelect
              label={f.label || f.key}
              options={f.options ?? []}
              value={props.values[f.key] ?? ""}
              onSelect={(v) => props.onChange(f.key, v)}
              error={props.errors[f.key]}
            />
            {f.restricted === false && (
              <Field
                label={`${f.label || f.key}: ${t("objects.otherValue")}`}
                value={props.values[f.key] ?? ""}
                onChange={(v) => props.onChange(f.key, v)}
              />
            )}
          </div>
        ) : (
          <Field
            key={f.key}
            label={f.label || f.key}
            value={props.values[f.key] ?? ""}
            onChange={(v) => props.onChange(f.key, v)}
            error={props.errors[f.key]}
          />
        ),
      )}
    </div>
  );
}

/** Trasa /obiekty/:key/rekordy albo /systemy/:sysSlug/obiekty/:key/rekordy. */
export function ObjectRecordsPage() {
  const { key, sysSlug } = useParams();
  const [def, setDef] = useState<ObjectDef | null>(null);
  const [records, setRecords] = useState<RecordItem[]>([]);
  const [offset, setOffset] = useState(0);
  const [hasNext, setHasNext] = useState(false);
  const [error, setError] = useState("");
  // null = okno zamknięte, "" = nowy rekord, id = edycja
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [deleting, setDeleting] = useState<RecordItem | null>(null);
  const [expand, setExpand] = useState<string[]>([]);
  const rels = useRelations(def);
  const loadPage = (at: number, names: string[] = expand) => {
    if (!key) return;
    const ex = names.length ? `&expand=${encodeURIComponent(names.join(","))}` : "";
    void api<RecordItem[]>(`/api/objects/${key}/records?offset=${at}&limit=${PAGE + 1}${ex}`)
      .then((rows) => {
        setRecords(rows.slice(0, PAGE));
        setHasNext(rows.length > PAGE);
        setOffset(at);
        setError("");
      })
      .catch((e: unknown) => setError(apiMessage(e)));
  };
  useEffect(() => {
    if (!key) return;
    void api<ObjectDef>(`/api/objects/${key}`)
      .then(setDef)
      .catch((e: unknown) => setError(apiMessage(e)));
    loadPage(0);
  }, [key]);
  if (!def) return error ? <ErrorNote label={error} /> : null;
  // rekordy wchodzone z systemu: tylko podgląd — dane edytuje się na ekranie /obiekty
  const readOnly = Boolean(sysSlug);
  const objectUrl = sysSlug ? `/systemy/${sysSlug}/obiekty/${def.key}` : `/obiekty/${def.key}`;
  const crumbs = [
    ...(sysSlug
      ? [
          { label: t("nav.systems"), to: "/systemy" },
          { label: sysSlug, to: `/systemy/${sysSlug}` },
        ]
      : [{ label: t("objects.title"), to: "/obiekty" }]),
    { label: def.name, to: objectUrl },
    { label: t("objects.records") },
  ];
  // do edycji wchodzą tylko pola niezmaskowane — serwer zwraca je jako zamaskowane, więc ich nie nadpisujemy
  const open = (r: RecordItem | null) => {
    const init: Record<string, string> = {};
    if (r)
      for (const f of def.fields) {
        if (f.masked) continue;
        const raw = r.data[f.key];
        // relacja rozwinięta w tabeli: w polu referencji leży rekord, do formularza idzie jego id
        const v = f.type === "reference" && raw && typeof raw === "object" ? (raw as { id?: unknown }).id : raw;
        if (v !== undefined && v !== null) init[f.key] = typeof v === "object" ? JSON.stringify(v) : String(v);
      }
    setDraft(init);
    setFormError("");
    setFieldErrors({});
    setEditing(r ? r.id : "");
  };
  // zmiana wartości pola usuwa jego błąd walidacji
  const setField = (k: string, v: string) => {
    setDraft((d) => ({ ...d, [k]: v }));
    setFieldErrors((fe) => {
      if (!(k in fe)) return fe;
      const next = { ...fe };
      delete next[k];
      return next;
    });
  };
  const submit = () => {
    const req = editing
      ? api(`/api/objects/records/${editing}`, { method: "PATCH", json: draft })
      : api(`/api/objects/${def.key}/records`, { method: "POST", json: draft });
    void req
      .then(() => {
        setEditing(null);
        loadPage(offset);
      })
      .catch((e: unknown) => {
        const { fields, rest } = splitFieldErrors(def, e);
        setFieldErrors(fields);
        setFormError(rest.length ? rest.join(" ") : e instanceof ApiError ? e.message : apiMessage(e));
      });
  };
  const confirmDelete = () => {
    const id = deleting?.id;
    setDeleting(null);
    if (!id) return;
    void api(`/api/objects/records/${id}`, { method: "DELETE" })
      .then(() => loadPage(records.length === 1 && offset > 0 ? offset - PAGE : offset))
      .catch((e: unknown) => setError(apiMessage(e)));
  };
  // relacje do przodu mają już kolumnę (pole referencji); wsteczne dostają własną
  const extraCols = rels.filter((r) => r.kind === "many" && expand.includes(r.name)).map((r) => r.name);
  const head: (string | null)[] = [...def.fields.map((f) => f.label || f.key), ...extraCols];
  if (!readOnly) head.push(null);
  const toggleExpand = (name: string, on: boolean) => {
    const next = on ? [...expand, name] : expand.filter((n) => n !== name);
    setExpand(next);
    loadPage(offset, next);
  };
  return (
    <Page
      crumbs={crumbs}
      actions={
        readOnly ? undefined : (
          <Button variant="primary" icon="plus" onClick={() => open(null)}>
            {t("objects.addRecord")}
          </Button>
        )
      }
    >
      {error && <ErrorNote label={error} onRetry={() => loadPage(offset)} />}
      <div className="grid gap-4">
        {rels.length > 0 && (
          <ToggleList
            label={t("rec.expand")}
            options={rels.map((r) => ({ key: r.name, label: r.name, hint: describeRelation(r) }))}
            selected={expand}
            onToggle={toggleExpand}
          />
        )}
        <Card
          title={`${t("objects.records")} ${records.length ? `${offset + 1}–${offset + records.length}` : ""}`}
          noPadding
          actions={
            <>
              <Button variant="ghost" disabled={offset === 0} onClick={() => loadPage(Math.max(0, offset - PAGE))}>
                {t("rec.prev")}
              </Button>
              <span className="px-1 text-xs text-muted">
                {t("rec.page")} {Math.floor(offset / PAGE) + 1}
              </span>
              <Button variant="ghost" disabled={!hasNext} onClick={() => loadPage(offset + PAGE)}>
                {t("rec.next")}
              </Button>
            </>
          }
        >
          {records.length === 0 ? (
            <EmptyState label={t("common.empty")} icon="objects" />
          ) : (
            <Table head={head}>
              {records.map((r) => (
                <TRow
                  key={r.id}
                  onClick={readOnly ? undefined : () => open(r)}
                  cells={[
                    ...def.fields.map((f) => (
                      <span key={f.key} className="min-w-0">
                        {expand.includes(f.key) ? showRelated(r.data[f.key]) : showValue(r.data[f.key])}
                      </span>
                    )),
                    ...extraCols.map((name) => (
                      <span key={`rel-${name}`} className="min-w-0">
                        {showRelated(r.data[name])}
                      </span>
                    )),
                    ...(readOnly
                      ? []
                      : [
                          <span key="akcje" className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                            <IconButton label={t("objects.editRecord")} icon="pencil" onClick={() => open(r)} />
                            <IconButton
                              label={t("objects.deleteRecord")}
                              icon="trash"
                              variant="danger"
                              onClick={() => setDeleting(r)}
                            />
                          </span>,
                        ]),
                  ]}
                />
              ))}
            </Table>
          )}
        </Card>
      </div>
      {editing !== null && (
        <Modal
          title={editing ? t("objects.editRecord") : t("objects.addRecord")}
          submitLabel={editing ? t("common.save") : t("objects.addRecord")}
          onClose={() => setEditing(null)}
          onSubmit={submit}
        >
          {formError && <p className="text-sm text-danger">{formError}</p>}
          <RecordFields def={def} values={draft} onChange={setField} errors={fieldErrors} />
        </Modal>
      )}
      {deleting && (
        <ConfirmDialog
          title={t("objects.deleteRecord")}
          message={t("rec.deleteConfirm")}
          onCancel={() => setDeleting(null)}
          onConfirm={confirmDelete}
        />
      )}
    </Page>
  );
}
