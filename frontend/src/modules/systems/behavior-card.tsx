/** Zachowanie endpointu i wysyłanie zdarzeń jako formularz: wybór z list zamiast pisania JSON-a.
 * Klucze spoza formularza (np. expand, conflict_code) są zachowywane przy każdej zmianie. */

import { useEffect, useState } from "react";
import { api } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import { Button, Card, ChipsSelect, Field, IconButton, SwitchField } from "../design_system";

registerMessages({
  "bh.title": "Co robi endpoint",
  "bh.hint": "Domyślnie endpoint tylko zwraca ustaloną odpowiedź. Tu możesz kazać mu zapisywać lub czytać rekordy obiektu i wysyłać zdarzenia.",
  "bh.kind": "Operacja na rekordzie",
  "bh.kind.none": "brak",
  "bh.kind.create": "utwórz",
  "bh.kind.get": "pobierz",
  "bh.kind.list": "lista",
  "bh.kind.update": "zmień",
  "bh.kind.delete": "usuń",
  "bh.kind.set_field": "ustaw pole",
  "bh.object": "Obiekt",
  "bh.pick": "— wybierz —",
  "bh.id": "Identyfikator rekordu",
  "bh.idHint": "Zwykle {{request.path.id}}, czyli id z adresu.",
  "bh.map": "Wartości pól (puste pole = pominięte)",
  "bh.field": "Pole do ustawienia",
  "bh.value": "Wartość",
  "bh.pub": "Wysyłanie zdarzeń po sukcesie",
  "bh.pubHint": "Po udanym wywołaniu endpoint wyśle wiadomość na wybrane kanały.",
  "bh.topic": "Temat (topic)",
  "bh.queue": "Kolejka",
  "bh.none": "— nie wysyłaj —",
  "bh.webhook": "Webhook (wywołanie zewnętrznego adresu)",
  "bh.url": "Adres URL",
  "bh.payload": "Treść wiadomości",
  "bh.payloadKey": "Nazwa pola",
  "bh.payloadVal": "Wartość",
  "bh.addRow": "Dodaj pole",
  "bh.delRow": "Usuń pole",
  "bh.complex": "Treść wiadomości jest złożona: edytuj ją w widoku zaawansowanym (JSON).",
  "bh.bindings": "Podpowiedzi wartości: kliknij pole i wybierz binding albo wpisz stałą.",
});

type Obj = Record<string, unknown>;
type Named = { slug?: string; key?: string; name?: string; fields?: { key: string }[] };

const KINDS = ["none", "create", "get", "list", "update", "delete", "set_field"] as const;
const NEEDS_ID = ["get", "update", "delete", "set_field"];
const inputClass =
  "w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm outline-none focus:border-accent";

function Pick(props: {
  label: string;
  value: string;
  options: { value: string; label: string }[];
  empty: string;
  disabled?: boolean;
  onChange: (v: string) => void;
}) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-muted">{props.label}</span>
      <select
        className={inputClass}
        aria-label={props.label}
        value={props.value}
        disabled={props.disabled}
        onChange={(e) => props.onChange(e.target.value)}
      >
        <option value="">{props.empty}</option>
        {props.value && !props.options.some((o) => o.value === props.value) && (
          <option value={props.value}>{props.value}</option>
        )}
        {props.options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

/** Pole tekstowe wartości z podpowiedziami bindingów (datalist). */
function ValueInput(props: { label: string; value: string; list: string; disabled?: boolean; onChange: (v: string) => void }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-muted">{props.label}</span>
      <input
        className={`${inputClass} font-mono text-xs`}
        aria-label={props.label}
        list={props.list}
        value={props.value}
        disabled={props.disabled}
        onChange={(e) => props.onChange(e.target.value)}
      />
    </label>
  );
}

export function BehaviorCard(props: {
  epId: string;
  path: string;
  behavior: Obj | null;
  publish: Obj | null;
  readonly: boolean;
  onBehavior: (b: Obj | null) => void;
  onPublish: (p: Obj | null) => void;
}) {
  const [objects, setObjects] = useState<Named[]>([]);
  const [topics, setTopics] = useState<Named[]>([]);
  const [queues, setQueues] = useState<Named[]>([]);
  const [fields, setFields] = useState<string[]>([]);
  useEffect(() => {
    const list = (url: string, set: (l: Named[]) => void) =>
      void api<Named[]>(url)
        .then((l) => set(Array.isArray(l) ? l : []))
        .catch(() => set([]));
    list("/api/objects?limit=200", setObjects);
    list("/api/topics", setTopics);
    list("/api/queues", setQueues);
  }, []);

  const behavior = props.behavior;
  const publish = props.publish;
  const kind = String(behavior?.kind ?? "none");
  const objKey = String(behavior?.object ?? "");
  useEffect(() => {
    if (!objKey) return setFields([]);
    void api<Named>(`/api/objects/${objKey}`)
      .then((o) => setFields((o.fields ?? []).map((f) => f.key)))
      .catch(() => setFields([]));
  }, [objKey]);

  const params = [...props.path.matchAll(/\{(\w+)\}/g)].map((m) => m[1]);
  const bindings = [
    ...params.map((p) => `{{request.path.${p}}}`),
    "{{request.query.nazwa}}",
    "{{request.header.x-nazwa}}",
    "{{request.body.pole}}",
    "{{record.id}}",
    "{{record.pole}}",
    "{{now}}",
    "{{uuid}}",
    "{{seq}}",
  ];
  const list = `bind-${props.epId}`;

  const setB = (patch: Obj) => props.onBehavior({ ...(behavior ?? {}), ...patch });
  const setKind = (k: string) => {
    if (k === "none") return props.onBehavior(null);
    const next: Obj = { kind: k, object: objKey };
    if (NEEDS_ID.includes(k)) next.id = String(behavior?.id ?? "{{request.path.id}}");
    props.onBehavior(next);
  };
  const map = (behavior?.map ?? {}) as Record<string, string>;
  const setMap = (key: string, v: string) => {
    const next = { ...map };
    if (v === "") delete next[key];
    else next[key] = v;
    setB({ map: next });
  };

  const opt = (l: Named[], k: "slug" | "key") =>
    l.filter((x) => x[k]).map((x) => ({ value: String(x[k]), label: x.name && x.name !== x[k] ? `${x.name} (${x[k]})` : String(x[k]) }));
  const setP = (patch: Obj) => {
    const next = { ...(publish ?? {}), ...patch };
    for (const k of Object.keys(next)) if (next[k] === undefined || next[k] === "" || next[k] === null) delete next[k];
    props.onPublish(Object.keys(next).length ? next : null);
  };
  const webhook = publish?.webhook as Obj | undefined;

  return (
    <Card title={t("bh.title")} subtitle={t("bh.hint")} collapsible storageKey={`endpoint.${props.epId}.behavior`}>
      <datalist id={list}>
        {bindings.map((b) => (
          <option key={b} value={b} />
        ))}
      </datalist>
      <div className="grid gap-3">
        <ChipsSelect
          label={t("bh.kind")}
          options={KINDS.map((k) => t(`bh.kind.${k}`))}
          value={t(`bh.kind.${KINDS.includes(kind as never) ? kind : "none"}`)}
          disabled={props.readonly}
          onSelect={(v) => setKind(KINDS.find((k) => t(`bh.kind.${k}`) === v) ?? "none")}
        />
        {behavior && (
          <Pick
            label={t("bh.object")}
            value={objKey}
            options={opt(objects, "key")}
            empty={t("bh.pick")}
            disabled={props.readonly}
            onChange={(v) => setB({ object: v, ...(kind === "create" ? { map: {} } : {}) })}
          />
        )}
        {behavior && NEEDS_ID.includes(kind) && (
          <>
            <ValueInput
              label={t("bh.id")}
              value={String(behavior.id ?? "")}
              list={list}
              disabled={props.readonly}
              onChange={(v) => setB({ id: v })}
            />
            <p className="-mt-2 text-xs text-muted">{t("bh.idHint")}</p>
          </>
        )}
        {kind === "create" && objKey && (
          <div className="grid gap-2">
            <span className="text-xs font-medium uppercase tracking-wide text-muted">{t("bh.map")}</span>
            {fields.map((f) => (
              <div key={f} className="grid items-end gap-2 sm:grid-cols-[10rem_1fr]">
                <span className="pb-2 font-mono text-xs">{f}</span>
                <ValueInput
                  label={f}
                  value={map[f] ?? ""}
                  list={list}
                  disabled={props.readonly}
                  onChange={(v) => setMap(f, v)}
                />
              </div>
            ))}
            <p className="text-xs text-muted">{t("bh.bindings")}</p>
          </div>
        )}
        {kind === "set_field" && objKey && (
          <div className="grid gap-2 sm:grid-cols-2">
            <Pick
              label={t("bh.field")}
              value={String(behavior?.field ?? "")}
              options={fields.map((f) => ({ value: f, label: f }))}
              empty={t("bh.pick")}
              disabled={props.readonly}
              onChange={(v) => setB({ field: v })}
            />
            <ValueInput
              label={t("bh.value")}
              value={String(behavior?.value ?? "")}
              list={list}
              disabled={props.readonly}
              onChange={(v) => setB({ value: v })}
            />
          </div>
        )}

        <hr className="border-line" />
        <div>
          <h3 className="text-sm font-semibold">{t("bh.pub")}</h3>
          <p className="text-xs text-muted">{t("bh.pubHint")}</p>
        </div>
        <div className="grid gap-2 sm:grid-cols-2">
          <Pick
            label={t("bh.topic")}
            value={String(publish?.topic ?? "")}
            options={opt(topics, "slug")}
            empty={t("bh.none")}
            disabled={props.readonly}
            onChange={(v) => setP({ topic: v })}
          />
          <Pick
            label={t("bh.queue")}
            value={String(publish?.queue ?? "")}
            options={opt(queues, "slug")}
            empty={t("bh.none")}
            disabled={props.readonly}
            onChange={(v) => setP({ queue: v })}
          />
        </div>
        <SwitchField
          label={t("bh.webhook")}
          checked={Boolean(webhook)}
          disabled={props.readonly}
          onChange={(on) => setP({ webhook: on ? { url: "" } : undefined })}
        />
        {webhook && (
          <Field
            label={t("bh.url")}
            value={String(webhook.url ?? "")}
            disabled={props.readonly}
            onChange={(v) => setP({ webhook: { ...webhook, url: v } })}
          />
        )}
        {publish && (
          <PayloadRows
            payload={publish.payload}
            list={list}
            readonly={props.readonly}
            onChange={(p) => setP({ payload: p })}
          />
        )}
      </div>
    </Card>
  );
}

/** Treść wiadomości jako wiersze „pole → wartość”; złożone (zagnieżdżone) ładunki zostają w JSON-ie. */
function PayloadRows(props: {
  payload: unknown;
  list: string;
  readonly: boolean;
  onChange: (p: Obj | undefined) => void;
}) {
  const flat =
    props.payload === undefined ||
    (typeof props.payload === "object" &&
      props.payload !== null &&
      !Array.isArray(props.payload) &&
      Object.values(props.payload as Obj).every((v) => typeof v !== "object" || v === null));
  const [rows, setRows] = useState<[string, string][]>(() =>
    flat ? Object.entries((props.payload ?? {}) as Obj).map(([k, v]) => [k, String(v ?? "")]) : [],
  );
  if (!flat) return <p className="text-xs text-muted">{t("bh.complex")}</p>;
  const push = (next: [string, string][]) => {
    setRows(next);
    const out: Obj = {};
    for (const [k, v] of next) if (k) out[k] = v;
    props.onChange(Object.keys(out).length ? out : undefined);
  };
  return (
    <div className="grid gap-2">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wide text-muted">{t("bh.payload")}</span>
        {!props.readonly && (
          <Button icon="plus" onClick={() => push([...rows, ["", ""]])}>
            {t("bh.addRow")}
          </Button>
        )}
      </div>
      {rows.map(([k, v], i) => (
        <div key={i} className="grid items-end gap-2 sm:grid-cols-[10rem_1fr_auto]">
          <Field
            label={t("bh.payloadKey")}
            value={k}
            disabled={props.readonly}
            onChange={(nk) => push(rows.map((r, j) => (j === i ? [nk, r[1]] : r)))}
          />
          <ValueInput
            label={t("bh.payloadVal")}
            value={v}
            list={props.list}
            disabled={props.readonly}
            onChange={(nv) => push(rows.map((r, j) => (j === i ? [r[0], nv] : r)))}
          />
          {!props.readonly && (
            <IconButton
              label={t("bh.delRow")}
              icon="trash"
              variant="danger"
              onClick={() => push(rows.filter((_, j) => j !== i))}
            />
          )}
        </div>
      ))}
    </div>
  );
}
