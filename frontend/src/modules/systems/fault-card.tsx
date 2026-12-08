/** Karta „Stan działania” (W5): tryb awarii usługi albo endpointu z domyślnymi odpowiedziami,
 * dłuższą treścią błędu i własnym ciałem odpowiedzi (np. tryb „błędny request”). */

import { registerMessages, t } from "../../shared/i18n";
import { Card, ChipsSelect, TextField } from "../design_system";

registerMessages({
  "fault.title": "Stan działania",
  "fault.serviceHint":
    "Dotyczy wszystkich endpointów tej usługi. Działa także na usługach tylko do podglądu.",
  "fault.endpointHint":
    "Tylko ten endpoint. Awaria całej usługi ma pierwszeństwo.",
  "fault.mode": "Tryb",
  "fault.status": "Status HTTP",
  "fault.statusHint":
    "Status HTTP (100-599). Puste: domyślny dla trybu: niedostępna 503, timeout 504, błąd 500, błędny request 400.",
  "fault.code": "Kod błędu",
  "fault.message": "Treść błędu",
  "fault.delay": "Czas [ms] (np. 3000, 2s albo 1000-5000)",
  "fault.body": "Własne ciało odpowiedzi",
  "fault.bodyHint":
    'Puste: standardowe {"error": {"code", "message"}}. Bindingi: {{error.status}}, {{error.code}}, {{error.message}}. SOAP: wklej kopertę XML.',
  "fault.desc.ok": "Usługa odpowiada zgodnie z definicją.",
  "fault.desc.unavailable":
    "Każde żądanie dostaje błąd niedostępności (domyślnie 503; SOAP: Fault soap:Server).",
  "fault.desc.timeout":
    "Odpowiedź przychodzi dopiero po czasie (domyślnie 30 s) i jest 504. Klient zwykle wcześniej zrywa.",
  "fault.desc.reset":
    "Połączenie zrywa się w trakcie odpowiedzi. Klient dostaje błąd sieci, nie status HTTP.",
  "fault.desc.slow": "Normalna odpowiedź, ale opóźniona (domyślnie 3 s).",
  "fault.desc.error":
    "Permanentny błąd serwera (domyślnie 500; SOAP: Fault soap:Server).",
  "fault.desc.bad_request":
    "Każde żądanie jest odrzucane jako błędne (domyślnie 400) z ciałem, które tu podasz.",
  "fault.label.ok": "dostępna",
  "fault.label.unavailable": "niedostępna",
  "fault.label.timeout": "timeout",
  "fault.label.reset": "zerwane połączenie",
  "fault.label.slow": "opóźniona",
  "fault.label.error": "permanentny błąd",
  "fault.label.bad_request": "błędny request",
});

export const FAULT_MODES = [
  "ok",
  "unavailable",
  "timeout",
  "reset",
  "slow",
  "error",
  "bad_request",
] as const;
export type FaultMode = (typeof FAULT_MODES)[number];

export type FaultValue = {
  mode: FaultMode;
  status?: number;
  code?: string;
  message?: string;
  delay?: string;
  body?: string;
};

/** wartości zapisane per tryb (API: `fault_presets` usługi, `spec.fault.presets` endpointu) */
export type FaultPresets = Record<string, Partial<Omit<FaultValue, "mode">>>;

// domyślne odpowiedzi trybów (spójne z backendem, `FAULT_DEFAULTS`)
const FAULT_DEFAULTS: Record<
  string,
  { status: number; code: string; message: string }
> = {
  unavailable: {
    status: 503,
    code: "service.unavailable",
    message: "Usługa niedostępna.",
  },
  timeout: {
    status: 504,
    code: "service.timeout",
    message: "Usługa nie odpowiedziała w czasie.",
  },
  error: {
    status: 500,
    code: "service.error",
    message: "Wewnętrzny błąd usługi.",
  },
  bad_request: {
    status: 400,
    code: "service.bad_request",
    message: "Niepoprawne żądanie.",
  },
};

/** wartość pola trybu: zapis w presets → wartość odzwierciedlona w API → domyślna trybu. */
function modeValue(
  props: { value: FaultValue; presets?: FaultPresets },
  mode: string,
  field: keyof Omit<FaultValue, "mode">,
): string | undefined {
  const preset = (props.presets ?? {})[mode] ?? {};
  const saved = preset[field];
  if (saved !== undefined && saved !== "") return String(saved);
  const shown = props.value[field];
  if (props.value.mode === mode && shown !== undefined && shown !== "")
    return String(shown);
  const fallback =
    FAULT_DEFAULTS[mode]?.[field as "status" | "code" | "message"];
  return fallback === undefined ? undefined : String(fallback);
}

/** Kontrolka trybu; `onChange` dostaje tylko zmienione pola. */
export function FaultCard(props: {
  scope: string;
  value: FaultValue;
  presets?: FaultPresets;
  onChange: (patch: Partial<FaultValue>) => void;
}) {
  const mode = props.value.mode;
  const withBody =
    mode === "unavailable" ||
    mode === "error" ||
    mode === "timeout" ||
    mode === "bad_request";
  const withDelay = mode === "timeout" || mode === "slow";
  const label = (m: FaultMode) => t(`fault.label.${m}`);
  // pola pokazują wartości zaznaczonego trybu: zapis → domyślne trybu
  const field = (name: "status" | "code" | "message" | "delay" | "body") =>
    modeValue({ value: props.value, presets: props.presets }, mode, name);
  return (
    <Card
      title={t("fault.title")}
      collapsible
      storageKey={`${props.scope}.fault`}
      subtitle={t(
        props.scope === "service" ? "fault.serviceHint" : "fault.endpointHint",
      )}
    >
      <div className="grid gap-2">
        <ChipsSelect
          label={t("fault.mode")}
          options={FAULT_MODES.map(label)}
          value={label(mode)}
          onSelect={(v) =>
            props.onChange({
              mode: FAULT_MODES.find((m) => label(m) === v) ?? "ok",
            })
          }
        />
        <p
          className={`text-xs ${mode === "ok" ? "text-muted" : "text-danger"}`}
        >
          {t(`fault.desc.${mode}`)}
        </p>
        {withBody && (
          <>
            <div className="grid gap-2 sm:grid-cols-2">
              <TextField
                label={t("fault.status")}
                value={field("status") ?? ""}
                number
                hint={t("fault.statusHint")}
                onCommit={(v) =>
                  props.onChange({ status: v === "" ? undefined : Number(v) })
                }
              />
              <TextField
                label={t("fault.code")}
                value={field("code") ?? ""}
                onCommit={(v) => props.onChange({ code: v })}
              />
            </div>
            <TextField
              label={t("fault.message")}
              value={field("message") ?? ""}
              multiline
              prose
              rows={3}
              onCommit={(v) => props.onChange({ message: v })}
            />
            <TextField
              label={t("fault.body")}
              value={field("body") ?? ""}
              multiline
              rows={5}
              hint={t("fault.bodyHint")}
              onCommit={(v) => props.onChange({ body: v })}
            />
          </>
        )}
        {withDelay && (
          <TextField
            label={t("fault.delay")}
            value={field("delay") ?? ""}
            onCommit={(v) => props.onChange({ delay: v })}
          />
        )}
      </div>
    </Card>
  );
}
