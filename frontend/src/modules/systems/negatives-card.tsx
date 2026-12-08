/** Odpowiedzi negatywne endpointu: reguły „gdy warunek, to błąd” sprawdzane po kolei przed sukcesem.
 * Każda reguła ma status, kod, komunikat i opcjonalne własne ciało (np. błąd walidacji w formacie systemu). */

import { useParams } from "react-router-dom";
import { registerMessages, t } from "../../shared/i18n";
import { Area, Button, Card, ChipsSelect, EmptyState, Field, IconButton } from "../design_system";

registerMessages({
  "neg.title": "Odpowiedzi negatywne",
  "neg.hint":
    "Sprawdzane po kolei przed odpowiedzią sukcesu. Pierwsza spełniona reguła odpowiada błędem. Błędy walidacji pól obiektu (reguły pól) dostają format z „Format odpowiedzi błędu” usługi.",
  "neg.add": "Dodaj regułę",
  "neg.rule": "Reguła",
  "neg.src": "Skąd wartość",
  "neg.field": "Pole",
  "neg.op": "Warunek",
  "neg.value": "Wartość",
  "neg.status": "Status",
  "neg.code": "Kod",
  "neg.message": "Komunikat",
  "neg.body": "Własne ciało (opcjonalnie)",
  "neg.bodyHint": "JSON z bindingami jak w odpowiedzi, np. {\"blad\": \"{{request.body.pole}}\"}. Puste: standardowy błąd.",
  "neg.complex": "Złożony warunek: edytuj w widoku zaawansowanym.",
  "neg.delete": "Usuń regułę",
  "neg.op.present": "jest",
  "neg.op.missing": "brak",
  "neg.op.eq": "=",
  "neg.op.ne": "≠",
  "neg.op.gt": ">",
  "neg.op.lt": "<",
  "neg.op.prefix": "zaczyna się od",
  "neg.op.suffix": "kończy się na",
});

export type NegativeRule = {
  when?: Record<string, unknown>;
  status?: number;
  code?: string;
  message?: string;
  body?: unknown;
};

const SOURCES = ["body", "query", "path", "header"] as const;
const OPS = ["present", "missing", "eq", "ne", "gt", "lt", "prefix", "suffix"] as const;

const isSimple = (when: Record<string, unknown> | undefined) =>
  !when || (!("all" in when) && !("any" in when) && !("not" in when) && SOURCES.includes(String(when.src ?? "body") as never));

export function NegativesCard(props: {
  rules: NegativeRule[];
  readonly: boolean;
  onChange: (rules: NegativeRule[]) => void;
}) {
  const set = (i: number, patch: Partial<NegativeRule>) =>
    props.onChange(props.rules.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const setWhen = (i: number, patch: Record<string, unknown>) =>
    set(i, { when: { src: "body", field: "", op: "present", ...(props.rules[i].when ?? {}), ...patch } });
  const opLabel = (op: string) => t(`neg.op.${op}`);
  return (
    <Card
      title={t("neg.title")}
      subtitle={t("neg.hint")}
      count={props.rules.length}
      collapsible
      storageKey={`endpoint.${useParams().epId}.negatives`}
      actions={
        !props.readonly ? (
          <Button
            icon="plus"
            onClick={() =>
              props.onChange([
                ...props.rules,
                {
                  when: { src: "body", field: "", op: "missing" },
                  status: 400,
                  code: "app.validation",
                  message: "",
                },
              ])
            }
          >
            {t("neg.add")}
          </Button>
        ) : undefined
      }
    >
      {props.rules.length === 0 ? (
        <EmptyState label={t("common.empty")} icon="systems" />
      ) : (
        <div className="grid gap-3">
          {props.rules.map((rule, i) => {
            const when = rule.when ?? {};
            const op = String(when.op ?? "present");
            const bodyText =
              rule.body === undefined || rule.body === null
                ? ""
                : typeof rule.body === "string"
                  ? rule.body
                  : JSON.stringify(rule.body, null, 2);
            return (
              <section key={i} className="grid gap-2 rounded-lg border border-line p-3" aria-label={`${t("neg.rule")} ${i + 1}`}>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wide text-muted">
                    {t("neg.rule")} {i + 1}
                  </span>
                  {!props.readonly && (
                    <IconButton
                      label={t("neg.delete")}
                      icon="trash"
                      variant="danger"
                      onClick={() => props.onChange(props.rules.filter((_, j) => j !== i))}
                    />
                  )}
                </div>
                {isSimple(rule.when) ? (
                  <div className="grid gap-2 sm:grid-cols-2">
                    <ChipsSelect
                      label={t("neg.src")}
                      options={[...SOURCES]}
                      value={String(when.src ?? "body")}
                      disabled={props.readonly}
                      onSelect={(v) => setWhen(i, { src: v })}
                    />
                    <Field
                      label={t("neg.field")}
                      value={String(when.field ?? "")}
                      disabled={props.readonly}
                      onChange={(v) => setWhen(i, { field: v })}
                    />
                    <ChipsSelect
                      label={t("neg.op")}
                      options={OPS.map(opLabel)}
                      value={opLabel(op)}
                      disabled={props.readonly}
                      onSelect={(v) => setWhen(i, { op: OPS.find((o) => opLabel(o) === v) ?? "present" })}
                    />
                    {op !== "present" && op !== "missing" && (
                      <Field
                        label={t("neg.value")}
                        value={String(when.value ?? "")}
                        disabled={props.readonly}
                        onChange={(v) => setWhen(i, { value: v })}
                      />
                    )}
                  </div>
                ) : (
                  <p className="text-xs text-muted">{t("neg.complex")}</p>
                )}
                <div className="grid gap-2 sm:grid-cols-2">
                  <Field
                    label={t("neg.status")}
                    value={String(rule.status ?? 400)}
                    number
                    disabled={props.readonly}
                    onChange={(v) => set(i, { status: Number(v) || 400 })}
                  />
                  <Field
                    label={t("neg.code")}
                    value={rule.code ?? ""}
                    disabled={props.readonly}
                    onChange={(v) => set(i, { code: v })}
                  />
                </div>
                <Area
                  label={t("neg.message")}
                  value={rule.message ?? ""}
                  rows={2}
                  disabled={props.readonly}
                  onChange={(v) => set(i, { message: v })}
                />
                <Area
                  label={t("neg.body")}
                  value={bodyText}
                  rows={4}
                  disabled={props.readonly}
                  onChange={(v) => set(i, { body: v === "" ? undefined : v })}
                />
                <p className="text-xs text-muted">{t("neg.bodyHint")}</p>
              </section>
            );
          })}
        </div>
      )}
    </Card>
  );
}

/** Ciało reguły z pola tekstowego: JSON gdy się da, inaczej tekst (np. koperta XML). */
export function normalizeRules(rules: NegativeRule[]): NegativeRule[] {
  return rules.map((r) => {
    if (typeof r.body !== "string") return r;
    try {
      return { ...r, body: JSON.parse(r.body) as unknown };
    } catch {
      return r;
    }
  });
}
