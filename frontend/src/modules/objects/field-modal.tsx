/** Okno jednego pola obiektu: etykieta, typ, opcje/referencja, przełączniki i reguły walidacji.
 * Każde pole edytuje się osobno. Zapis wysyła całą listę pól z podmienionym tym jednym. */

import { useEffect, useState } from "react";
import { api } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import { Button, ChipsSelect, Field, Icon, Modal, SwitchField } from "../design_system";
import type { FieldDef, FieldRules, ObjectDef } from ".";

registerMessages({
  "of.newField": "Nowe pole",
  "of.editField": "Pole",
  "of.key": "Klucz (nazwa w API)",
  "of.keyRename":
    "Zmiana klucza przeniesie wartości w rekordach, identyfikator i ścieżki komunikatów. Własne zachowania endpointów, generatory i mapowania ze starym kluczem popraw ręcznie.",
  "of.idHint": "Mocki REST i SOAP szukają rekordu po tym polu w /{obiekt}/{id}. Tylko jedno pole obiektu.",
  "of.searchHint":
    "Wartość tego pola wchodzi w złożony adres wyszukiwania mocków REST: /{obiekt}/{kod}/{nazwa}. Kolejność pól w obiekcie = kolejność wartości w adresie.",
  "of.rules": "Reguły walidacji",
  "of.nameRequired": "Podaj nazwę pola (etykietę albo klucz), np. client.",
  "of.reverseName": "Nazwa relacji wstecznej",
  "of.reverseHint":
    "Pod tą nazwą wskazany obiekt widzi rekordy tego obiektu: ?expand={nazwa} i /{obiekt}/{id}/{nazwa}. Puste = klucz tego obiektu.",
  "of.pickKeys": "Klucze picklisty",
  "of.pickNew": "Nowy klucz",
  "of.pickAdd": "Dodaj klucz",
  "of.pickRemove": "Usuń klucz",
  "of.pickEmpty": "Brak kluczy. Wpisz klucz i naciśnij Enter.",
  "of.restricted": "Lista zamknięta (restricted)",
  "of.restrictedHint":
    "Włączona: rekord przyjmie tylko klucz z listy, inaczej błąd walidacji. Wyłączona: lista to podpowiedź, przejdzie każda wartość.",
  "of.rulesHint":
    "Rekord łamiący regułę nie zapisze się, a mock odpowie błędem walidacji w formacie usługi.",
  "of.min": "Minimum",
  "of.max": "Maksimum",
  "of.minLength": "Min. długość",
  "of.maxLength": "Maks. długość",
  "of.pattern": "Wzorzec (wyrażenie regularne)",
  "of.message": "Komunikat błędu",
  "of.messageHint": "Jeden komunikat pola. Bindingi: {{label}}, {{field}}, {{value}}. Puste: komunikat domyślny.",
});

const TYPES = ["text", "number", "boolean", "date", "choice", "reference", "json"];
/** Nazwa typu w UI: `choice` to picklista. */
export const typeLabel = (type: string) => t(`objects.type.${type}`);

export function FieldModal(props: {
  field: FieldDef | null;
  existingKeys: string[];
  error?: string;
  onClose: () => void;
  /** to pole jest identyfikatorem w adresie mocków CRUD */
  isId?: boolean;
  onSave: (field: FieldDef, isId: boolean) => void;
}) {
  const isNew = props.field === null;
  const [f, setF] = useState<FieldDef>(
    props.field ?? {
      key: "",
      label: "",
      type: "text",
      required: false,
      unique: false,
      masked: false,
    },
  );
  const [isId, setIsId] = useState(Boolean(props.isId));
  const [nameError, setNameError] = useState("");
  const rules: FieldRules = f.rules ?? {};
  const set = (patch: Partial<FieldDef>) => setF({ ...f, ...patch });
  const setRule = (name: keyof FieldRules, value: string) => {
    const next: FieldRules = { ...rules };
    if (value.trim() === "") delete next[name];
    else if (name === "pattern" || name === "message") next[name] = value;
    else next[name] = Number(value.replace(",", "."));
    set({ rules: next });
  };
  const ruleText = (name: keyof FieldRules) => (rules[name] === undefined ? "" : String(rules[name]));
  const numeric = f.type === "number";
  const textual = f.type === "text" || f.type === "date" || f.type === "choice";
  return (
    <Modal
      title={isNew ? t("of.newField") : `${t("of.editField")}: ${props.field?.label || props.field?.key}`}
      submitLabel={t("common.save")}
      wide
      onClose={props.onClose}
      onSubmit={() => {
        // referencja bez nazwy: pole nazywa się jak obiekt docelowy (np. client)
        // istniejące pole z wyczyszczonym kluczem zostaje przy starym kluczu
        const key = isNew
          ? (f.key || f.label || (f.type === "reference" ? (f.reference ?? "") : "")).trim()
          : f.key.trim() || (props.field?.key ?? "");
        if (!key) {
          setNameError(t("of.nameRequired"));
          return;
        }
        props.onSave({ ...f, key, label: f.label || key }, isId);
      }}
    >
      <Field
        label={t("objects.fieldLabel")}
        value={f.label}
        onChange={(v) => {
          setNameError("");
          set({ label: v });
        }}
      />
      {nameError && <p className="text-sm text-danger">{nameError}</p>}
      <Field
        label={t("of.key")}
        value={f.key}
        placeholder={isNew ? f.label : props.field?.key}
        onChange={(v) => {
          setNameError("");
          set({ key: v });
        }}
      />
      {!isNew && f.key.trim() !== props.field?.key && (
        <p className="text-xs text-tint-amber">{t("of.keyRename")}</p>
      )}
      <ChipsSelect
        label={t("objects.fieldType")}
        options={TYPES.map(typeLabel)}
        value={typeLabel(f.type)}
        disabled={!isNew}
        onSelect={(v) => set({ type: TYPES.find((x) => typeLabel(x) === v) ?? "text" })}
      />
      {f.type === "choice" && (
        <PicklistEditor
          options={f.options ?? []}
          restricted={f.restricted !== false}
          onChange={(options, restricted) => set({ options, restricted })}
        />
      )}
      {f.type === "reference" && (
        <>
          <ReferencePicker value={f.reference ?? ""} onChange={(v) => set({ reference: v })} />
          <Field
            label={t("of.reverseName")}
            value={f.reverse_name ?? ""}
            onChange={(v) => set({ reverse_name: v })}
          />
          <p className="text-xs text-muted">{t("of.reverseHint")}</p>
        </>
      )}
      <SwitchField
        label={t("objects.idField")}
        hint={t("of.idHint")}
        checked={isId}
        onChange={(v) => {
          setIsId(v);
          // identyfikator musi wskazywać jeden rekord: od razu unikalny
          if (v) set({ unique: true });
        }}
      />
      <SwitchField label={t("objects.required")} checked={f.required} onChange={(v) => set({ required: v })} />
      <SwitchField label={t("objects.uniqueField")} checked={f.unique} onChange={(v) => set({ unique: v })} />
      <SwitchField
        label={t("objects.searchable")}
        hint={t("of.searchHint")}
        checked={f.searchable === true}
        onChange={(v) => set({ searchable: v })}
      />
      <SwitchField label={t("objects.maskedField")} checked={f.masked} onChange={(v) => set({ masked: v })} />
      {(numeric || textual) && (
        <fieldset className="grid gap-2 rounded-lg border border-line p-3">
          <legend className="px-1 text-xs font-medium uppercase tracking-wide text-muted">{t("of.rules")}</legend>
          <p className="text-xs text-muted">{t("of.rulesHint")}</p>
          {numeric ? (
            <div className="grid gap-2 sm:grid-cols-2">
              <Field label={t("of.min")} value={ruleText("min")} number onChange={(v) => setRule("min", v)} />
              <Field label={t("of.max")} value={ruleText("max")} number onChange={(v) => setRule("max", v)} />
            </div>
          ) : (
            <>
              <div className="grid gap-2 sm:grid-cols-2">
                <Field
                  label={t("of.minLength")}
                  value={ruleText("min_length")}
                  number
                  onChange={(v) => setRule("min_length", v)}
                />
                <Field
                  label={t("of.maxLength")}
                  value={ruleText("max_length")}
                  number
                  onChange={(v) => setRule("max_length", v)}
                />
              </div>
              <Field
                label={t("of.pattern")}
                value={ruleText("pattern")}
                placeholder="[A-Z]{3}-\d+"
                onChange={(v) => setRule("pattern", v)}
              />
            </>
          )}
          <Field label={t("of.message")} value={ruleText("message")} onChange={(v) => setRule("message", v)} />
          <p className="text-xs text-muted">{t("of.messageHint")}</p>
        </fieldset>
      )}
      {props.existingKeys.includes(f.key.trim()) && f.key.trim() !== props.field?.key && (
        <p className="text-sm text-danger">{t("objects.keyTaken")}</p>
      )}
      {props.error && <p className="text-sm text-danger">{props.error}</p>}
    </Modal>
  );
}

/** Wybór obiektu docelowego referencji: szukanie na serwerze (obiektów mogą być tysiące), kilka podpowiedzi. */
function ReferencePicker(props: { value: string; onChange: (key: string) => void }) {
  const [q, setQ] = useState(props.value);
  const [hits, setHits] = useState<string[]>([]);
  useEffect(() => {
    const timer = setTimeout(() => {
      void api<ObjectDef[]>(`/api/objects?q=${encodeURIComponent(q)}&limit=8`)
        .then((rows) => setHits(rows.map((o) => o.key)))
        .catch(() => setHits([]));
    }, 250);
    return () => clearTimeout(timer);
  }, [q]);
  return (
    <div className="grid gap-1">
      <Field label={t("objects.reference")} value={q} onChange={setQ} />
      <ChipsSelect
        label={t("objects.referenceHits")}
        options={hits}
        value={props.value}
        onSelect={(v) => {
          setQ(v);
          props.onChange(v);
        }}
      />
    </div>
  );
}

/** Klucze picklisty dodawane pojedynczo (Enter albo „Dodaj klucz”) i przełącznik listy zamkniętej. */
function PicklistEditor(props: {
  options: string[];
  restricted: boolean;
  onChange: (options: string[], restricted: boolean) => void;
}) {
  const [draft, setDraft] = useState("");
  const add = () => {
    const key = draft.trim();
    if (!key) return;
    if (!props.options.includes(key)) props.onChange([...props.options, key], props.restricted);
    setDraft("");
  };
  return (
    <fieldset className="grid gap-2 rounded-lg border border-line p-3">
      <legend className="px-1 text-xs font-medium uppercase tracking-wide text-muted">{t("of.pickKeys")}</legend>
      {props.options.length === 0 ? (
        <p className="text-xs text-muted">{t("of.pickEmpty")}</p>
      ) : (
        <ul className="flex flex-wrap gap-1" aria-label={t("of.pickKeys")}>
          {props.options.map((o) => (
            <li
              key={o}
              className="inline-flex items-center gap-1 rounded-full border border-line bg-raised py-0.5 pl-2.5 pr-1 font-mono text-xs"
            >
              {o}
              <button
                type="button"
                aria-label={`${t("of.pickRemove")}: ${o}`}
                className="rounded-full p-0.5 text-muted hover:bg-surface hover:text-danger"
                onClick={() => props.onChange(props.options.filter((x) => x !== o), props.restricted)}
              >
                <Icon name="close" className="h-3 w-3" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex items-end gap-2">
        <label className="block min-w-0 flex-1 text-sm">
          <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-muted">{t("of.pickNew")}</span>
          <input
            value={draft}
            name={t("of.pickNew")}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              // Enter dodaje klucz zamiast wysyłać całe okno
              if (e.key === "Enter") {
                e.preventDefault();
                add();
              }
            }}
            className="w-full rounded-lg border border-field bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
          />
        </label>
        <Button icon="plus" onClick={add}>
          {t("of.pickAdd")}
        </Button>
      </div>
      <SwitchField
        label={t("of.restricted")}
        hint={t("of.restrictedHint")}
        checked={props.restricted}
        onChange={(v) => props.onChange(props.options, v)}
      />
    </fieldset>
  );
}
