/** Formularz poświadczenia w oknie: nazwa, rodzaj (chipy) i pola rodzaju z API. */

import { t } from "../../shared/i18n";
import { Area, ChipsSelect, Field } from "../design_system";
import { CHOICES, HIDDEN_FIELDS, KIND_ORDER, MULTILINE_FIELDS, type CredentialKind, type KindInfo } from "./kinds";

export type Draft = { name: string; kind: CredentialKind; values: Record<string, string> };

/** Błąd pola z `issues` serwera (`secret.token: uzupełnij pole`). */
export function issueFor(issues: string[], field: string): string | undefined {
  const hit = issues.find((i) => i.startsWith(`secret.${field}:`) || i.startsWith(`meta.${field}:`));
  return hit ? hit.slice(hit.indexOf(":") + 1).trim() : undefined;
}

export function KindFields(props: {
  info: KindInfo;
  values: Record<string, string>;
  onChange: (values: Record<string, string>) => void;
  issues: string[];
  secretOnly?: boolean;
}) {
  const set = (key: string, value: string) => props.onChange({ ...props.values, [key]: value });
  const fields = props.secretOnly
    ? props.info.secret_fields
    : [...props.info.secret_fields, ...props.info.meta_required, ...props.info.meta_optional];
  return (
    <>
      {fields.map((f) => {
        const label = t(`cred.field.${f}`);
        if (CHOICES[f])
          return (
            <ChipsSelect
              key={f}
              label={label}
              options={CHOICES[f]!}
              value={props.values[f] || CHOICES[f]![0]!}
              onSelect={(v) => set(f, v)}
              error={issueFor(props.issues, f)}
            />
          );
        if (MULTILINE_FIELDS.has(f))
          return <Area key={f} label={label} value={props.values[f] ?? ""} onChange={(v) => set(f, v)} rows={5} />;
        return (
          <Field
            key={f}
            label={label}
            value={props.values[f] ?? ""}
            onChange={(v) => set(f, v)}
            password={HIDDEN_FIELDS.has(f)}
            error={issueFor(props.issues, f)}
          />
        );
      })}
    </>
  );
}

export function CredentialForm(props: {
  draft: Draft;
  kinds: KindInfo[];
  onChange: (draft: Draft) => void;
  issues: string[];
}) {
  const info = props.kinds.find((k) => k.kind === props.draft.kind) ?? props.kinds[0]!;
  const labels = KIND_ORDER.map((k) => t(`cred.kind.${k}`));
  return (
    <>
      <Field
        label={t("cred.name")}
        value={props.draft.name}
        onChange={(name) => props.onChange({ ...props.draft, name })}
        error={props.issues.find((i) => i.startsWith("name:"))?.slice(5).trim()}
      />
      <ChipsSelect
        label={t("cred.kind")}
        options={labels}
        value={t(`cred.kind.${props.draft.kind}`)}
        onSelect={(label) =>
          props.onChange({ ...props.draft, kind: KIND_ORDER[labels.indexOf(label)]!, values: {} })
        }
      />
      <KindFields
        info={info}
        values={props.draft.values}
        onChange={(values) => props.onChange({ ...props.draft, values })}
        issues={props.issues}
      />
    </>
  );
}
