/** Oś kroków przebiegu: wejście → mapping → żądanie do C → odpowiedź C (albo błąd) → odpowiedź dla A. */

import { t } from "../../shared/i18n";
import { Badge } from "../design_system";

export type Step = Record<string, unknown> & { step: string };

function summary(s: Step): string {
  if (s.step === "target") {
    const parts = [`#${String(s.attempt)}`, String(s.outcome)];
    if (s.status) parts.push(`HTTP ${String(s.status)}`);
    if (s.duration_ms !== undefined) parts.push(`${String(s.duration_ms)} ms`);
    return parts.join(" · ");
  }
  if (s.step === "output") return `HTTP ${String(s.status)}`;
  if (s.step === "error_mapping") return [s.source, s.target].filter(Boolean).join(" → ");
  if (s.error) return String(s.error);
  return "";
}

function detail(s: Step): unknown {
  if (s.step === "input") return s.data;
  if (s.step === "request_mapping") return s.payload ?? s.error;
  if (s.step === "target") return { request: s.request, response: s.body, fault: s.fault, message: s.message };
  if (s.step === "output") return s.body;
  return s;
}

export function StepsView(props: { steps: Step[] }) {
  return (
    <ol className="grid gap-2" aria-label={t("conn.steps")}>
      {props.steps.map((s, i) => (
        <li key={i} className="rounded-lg border border-line">
          <details>
            <summary className="flex cursor-pointer flex-wrap items-center gap-2 px-3 py-2 text-sm">
              <Badge tone={s.step === "target" ? (s.outcome === "ok" ? "green" : "rose") : "neutral"}>{t(`conn.step.${s.step}`)}</Badge>
              <span className="text-xs text-muted">{summary(s)}</span>
            </summary>
            <pre className="max-h-64 overflow-auto border-t border-line bg-raised p-2 text-xs">{JSON.stringify(detail(s), null, 2)}</pre>
          </details>
        </li>
      ))}
    </ol>
  );
}
