/** channels: wspólne kontrolki kanałów Kafka/Rabbit — stan (W5), symulacja odrzuceń (W7), pole JSON. */

import { type ReactNode, useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import { Area, Badge, Button, Card, ChipsSelect, CopyText, InfoTooltip, TextField } from "../design_system";

registerMessages({
  "ch.connect": "Jak się podłączyć",
  "ch.connectHint": "Wklej te wartości w klienta testowanej aplikacji.",
  "ch.connectInfo": "Jak podłączyć klienta do serwera",
  "ch.kafkaLabel": "bootstrap.servers",
  "ch.amqpLabel": "URL AMQP",
  "ch.kafkaWire": "freerest ma wbudowany serwer — ten adres dostaje producent i konsument",
  "ch.amqpWire": "freerest ma wbudowany serwer — ten adres dostaje klient AMQP (vhost /)",
  "ch.brokerDown": "serwer freerest nie działa:",
  "ch.brokerOff":
    "wbudowany serwer wyłączony (port 0 w konfiguracji) — dostęp tylko przez adresy HTTP",
  "ch.brokersFailed": "nie udało się pobrać adresu serwera z backendu",
  "ch.server": "Serwer",
  "ch.restart": "Uruchom ponownie serwery",
  "ch.restarting": "Uruchamiam…",
  "ch.restartFailed": "restart się nie udał:",
  "ch.brokers": "Wbudowane serwery",
  "ch.brokersHint":
    "Tematy, kolejki (AMQP) i MCP w samym freerest. Gdy port tematów lub kolejek był zajęty przy starcie (np. po przeładowaniu backendu), uruchom je ponownie — tematy i kolejki zostają, klienci łączą się od nowa.",
  "ch.topicName": "Temat",
  "ch.queueName": "Kolejka",
  "ch.health": "Stan kanału i błędy konsumpcji",
  "ch.healthHint": "Symulacja awarii serwera i konsumenta — bez zmian w testowanej aplikacji.",
  "ch.state": "Stan",
  "ch.state.ok": "Kanał działa normalnie.",
  "ch.state.paused":
    "Publikacja wstrzymana: komunikaty są przyjmowane, ale czekają (held) i trafią dalej po wznowieniu.",
  "ch.state.unavailable": "Serwer niedostępny: publikacja i odczyt kończą się błędem 503.",
  "ch.rejectPercent": "Odrzucaj % komunikatów",
  "ch.rejectField": "…albo gdy pole (np. payload.kwota)",
  "ch.rejectOp": "operator",
  "ch.rejectValue": "wartość",
  "ch.rejectHint":
    "Odrzucony komunikat konsument „nackuje” — trafia do DLQ/DLT (jeśli skonfigurowane).",
  "ch.badJson": "Niepoprawny JSON.",
  "ch.label.ok": "działa",
  "ch.label.paused": "wstrzymany",
  "ch.label.unavailable": "niedostępny",
});

const STATES = ["ok", "paused", "unavailable"] as const;
const stateLabel = (state: string) => t(`ch.label.${state}`);
const OPS = ["eq", "ne", "gt", "lt", "prefix", "contains", "present"];

export type RejectRule = {
  percent: number;
  when: { field: string; op: string; value?: unknown } | null;
};
export type ChannelHealth = { state: string; reject: RejectRule };

/** Plakietka stanu kanału do nagłówków i list. */
export function StateBadge(props: { state: string }) {
  if (props.state === "ok") return null;
  return (
    <Badge tone={props.state === "paused" ? "amber" : "rose"}>{stateLabel(props.state)}</Badge>
  );
}

/** Stan kanału i reguła odrzucania; `onChange` dostaje fragment konfiguracji do zapisu. */
export function ChannelHealthCard(props: {
  value: ChannelHealth;
  onChange: (patch: Partial<ChannelHealth>) => void;
}) {
  const { state, reject } = props.value;
  const when = reject.when ?? { field: "", op: "eq", value: "" };
  const setWhen = (next: Partial<typeof when>) => {
    const merged = { ...when, ...next };
    props.onChange({ reject: { ...reject, when: merged.field ? merged : null } });
  };
  return (
    <Card title={t("ch.health")} subtitle={t("ch.healthHint")} collapsible storageKey="channel.health">
      <div className="grid gap-2">
        <ChipsSelect
          label={t("ch.state")}
          options={STATES.map((s) => stateLabel(s))}
          value={stateLabel(state) ?? state}
          onSelect={(v) =>
            props.onChange({ state: STATES.find((s) => stateLabel(s) === v) ?? "ok" })
          }
        />
        <p className={`text-xs ${state === "ok" ? "text-muted" : "text-danger"}`}>
          {t(`ch.state.${state}`)}
        </p>
        <div className="grid gap-2 sm:grid-cols-4">
          <TextField
            label={t("ch.rejectPercent")}
            value={String(reject.percent ?? 0)}
            number
            onCommit={(v) => props.onChange({ reject: { ...reject, percent: Number(v) || 0 } })}
          />
          <TextField
            label={t("ch.rejectField")}
            value={when.field}
            onCommit={(v) => setWhen({ field: v })}
          />
          <ChipsSelect
            label={t("ch.rejectOp")}
            options={OPS}
            value={when.op}
            onSelect={(v) => setWhen({ op: v })}
          />
          <TextField
            label={t("ch.rejectValue")}
            value={when.value === undefined || when.value === null ? "" : String(when.value)}
            onCommit={(v) => setWhen({ value: v })}
          />
        </div>
        <p className="text-xs text-muted">{t("ch.rejectHint")}</p>
      </div>
    </Card>
  );
}

/** Pole JSON zapisywane po wyjściu z pola (konfiguracja: schemat, argumenty nagłówków). */
export function JsonField(props: {
  label: string;
  value: unknown;
  onCommit: (value: unknown) => void;
  rows?: number;
}) {
  const text = props.value === null || props.value === undefined ? "" : JSON.stringify(props.value, null, 2);
  const [draft, setDraft] = useState(text);
  const [bad, setBad] = useState(false);
  useEffect(() => setDraft(text), [text]);
  return (
    <div
      onBlur={() => {
        if (draft === text) return;
        try {
          props.onCommit(draft.trim() ? JSON.parse(draft) : null);
          setBad(false);
        } catch {
          setBad(true);
        }
      }}
    >
      <Area label={props.label} value={draft} onChange={setDraft} rows={props.rows ?? 4} />
      {bad && <p className="text-xs text-danger">{t("ch.badJson")}</p>}
    </div>
  );
}

/** Parsuje JSON z pola formularza; `null` = błąd (pusty tekst daje `fallback`). */
export function parseJson<T>(text: string, fallback: T): T | null {
  if (!text.trim()) return fallback;
  try {
    return JSON.parse(text) as T;
  } catch {
    return null;
  }
}

export type Brokers = {
  kafka?: string;
  kafka_error?: string;
  rabbitmq?: string;
  rabbitmq_error?: string;
};

/** Status wbudowanych brokerów z `/api/brokers` i ich restart (`POST /api/brokers/restart`). */
function useBrokers() {
  const [b, setB] = useState<Brokers | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [restartError, setRestartError] = useState("");
  useEffect(() => {
    void api<Brokers>("/api/brokers")
      .then((r) => {
        setB(r);
        setFailed(false);
      })
      .catch(() => setFailed(true));
  }, []);
  const restart = async () => {
    setBusy(true);
    setRestartError("");
    try {
      setB(await api<Brokers>("/api/brokers/restart", { method: "POST" }));
      setFailed(false);
    } catch (e) {
      setRestartError(apiMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return { b, failed, busy, restartError, restart };
}

function RestartButton(props: { busy: boolean; onClick: () => void }) {
  return (
    <Button variant="secondary" disabled={props.busy} onClick={props.onClick}>
      {props.busy ? t("ch.restarting") : t("ch.restart")}
    </Button>
  );
}

/** Ustawienia: stan obu wbudowanych brokerów i przycisk ich ponownego uruchomienia.
 * `extra` — dalsze wiersze listy (para `dt`/`dd`) wstawiane przez `App`, np. serwery MCP. */
export function BrokersCard(props: { extra?: ReactNode }) {
  const { b, failed, busy, restartError, restart } = useBrokers();
  const line = (url: string | undefined, error: string | undefined) => {
    if (url) return <CopyText text={url} />;
    if (failed) return <span className="text-danger">{t("ch.brokersFailed")}</span>;
    if (!b) return <span className="text-muted">…</span>;
    if (error)
      return (
        <span className="text-danger">
          {t("ch.brokerDown")} {error}
        </span>
      );
    return <span className="text-muted">{t("ch.brokerOff")}</span>;
  };
  return (
    <Card
      title={t("ch.brokers")}
      subtitle={t("ch.brokersHint")}
      actions={<RestartButton busy={busy} onClick={() => void restart()} />}
    >
      <dl className="grid grid-cols-[auto_1fr] items-center gap-x-3 gap-y-1.5 text-sm">
        <dt className="text-muted">{t("nav.topics")}</dt>
        <dd className="min-w-0">{line(b?.kafka, b?.kafka_error)}</dd>
        <dt className="text-muted">{t("nav.queues")}</dt>
        <dd className="min-w-0">{line(b?.rabbitmq, b?.rabbitmq_error)}</dd>
        {props.extra}
      </dl>
      {restartError && (
        <p className="mt-2 text-sm text-danger">
          {t("ch.restartFailed")} {restartError}
        </p>
      )}
    </Card>
  );
}

/** „Jak się podłączyć” — adres wbudowanego brokera (Kafka bootstrap / AMQP URL) i nazwa kanału na drucie
 * (slug tematu / kolejki) do wklejenia w klienta testowanej aplikacji. Wspólna dla tematu i kolejki. */
export function ChannelAccessCard(props: { kind: "kafka" | "rabbit"; slug: string }) {
  const { b, failed, busy, restartError, restart } = useBrokers();
  const isKafka = props.kind === "kafka";
  const url = (isKafka ? b?.kafka : b?.rabbitmq) ?? "";
  const error = isKafka ? b?.kafka_error : b?.rabbitmq_error;
  let server: ReactNode;
  if (url) server = <CopyText text={url} label={t("ch.server")} />;
  else if (failed) server = <span className="text-danger">{t("ch.brokersFailed")}</span>;
  else if (!b) server = <span className="text-muted">…</span>;
  else if (error)
    server = (
      <span className="flex flex-wrap items-center gap-2">
        <span className="text-danger">
          {t("ch.brokerDown")} {error} {restartError && `(${t("ch.restartFailed")} ${restartError})`}
        </span>
        <RestartButton busy={busy} onClick={() => void restart()} />
      </span>
    );
  else server = <span className="text-muted">{t("ch.brokerOff")}</span>;
  return (
    <Card
      title={t("ch.connect")}
      subtitle={t("ch.connectHint")}
      info={
        <InfoTooltip
          ariaLabel={t("ch.connectInfo")}
          entries={[
            { term: t(isKafka ? "ch.kafkaLabel" : "ch.amqpLabel"), text: t(isKafka ? "ch.kafkaWire" : "ch.amqpWire") },
          ]}
        />
      }
    >
      <dl className="grid grid-cols-[auto_1fr] items-center gap-x-3 gap-y-1.5 text-sm">
        <dt className="text-muted">
          {t("ch.server")}{" "}
          <span className="text-xs">({t(isKafka ? "ch.kafkaLabel" : "ch.amqpLabel")})</span>
        </dt>
        <dd className="min-w-0">{server}</dd>
        <dt className="text-muted">{t(isKafka ? "ch.topicName" : "ch.queueName")}</dt>
        <dd className="min-w-0">
          <CopyText text={props.slug} label={t(isKafka ? "ch.topicName" : "ch.queueName")} />
        </dd>
      </dl>
    </Card>
  );
}
