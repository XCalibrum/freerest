/** live: strumień na żywo z wbudowanych brokerów (SSE `/api/live/stream`): publikacje na tematy Kafki
 * i kolejki RabbitMQ oraz zdarzenia samych brokerów (połączenia, metody protokołu, grupy, błędy).
 * Najnowsze na górze, do 1000 wpisów; wstrzymanie zbiera nowe w tle, filtr rodzajem, brokerem, systemem
 * i tekstem, rutyna protokołu (DEBUG) za przełącznikiem; klik w wiersz rozwija szczegóły. */

import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import { Badge, Button, ChipsSelect, EmptyState, Field, Page, SwitchField } from "../design_system";
import { tLogMessage } from "./log-en";

registerMessages(
  {
    "live.connecting": "Łączenie…",
    "live.on": "Na żywo",
    "live.offline": "Rozłączono — ponawiam",
    "live.paused": "Wstrzymano",
    "live.pause": "Wstrzymaj",
    "live.resume": "Wznów",
    "live.newCount": "nowe",
    "live.clear": "Wyczyść widok",
    "live.search": "Szukaj w kanale, kliencie, treści i payloadzie",
    "live.kind": "Rodzaj",
    "live.kindAll": "wszystko",
    "live.kindMessages": "komunikaty",
    "live.kindEvents": "zdarzenia serwera",
    "live.broker": "Kanał",
    "live.system": "System",
    "live.all": "wszystkie",
    "live.none": "bez systemu",
    "live.debug": "Szczegóły protokołu",
    "live.debugHint": "Fetch, Heartbeat, Metadata, ack, deliver…",
    "live.empty": "Czekam na ruch. Podłącz klienta albo opublikuj coś na temat lub do kolejki — pojawi się tutaj.",
    "live.noHits": "Nic nie pasuje do filtrów.",
    "live.headers": "Nagłówki",
    "live.payload": "Payload",
    "live.details": "Szczegóły",
    "live.source": "źródło",
    "live.client": "klient",
    "live.warning": "ostrzeżenie",
    "live.error": "błąd",
    "live.event": "zdarzenie",
  },
  {
    "live.connecting": "Connecting…",
    "live.on": "Live",
    "live.offline": "Disconnected — retrying",
    "live.paused": "Paused",
    "live.pause": "Pause",
    "live.resume": "Resume",
    "live.newCount": "new",
    "live.clear": "Clear view",
    "live.search": "Search channel, client, text and payload",
    "live.kind": "Kind",
    "live.kindAll": "everything",
    "live.kindMessages": "messages",
    "live.kindEvents": "server events",
    "live.broker": "Channel",
    "live.system": "System",
    "live.all": "all",
    "live.none": "no system",
    "live.debug": "Protocol details",
    "live.debugHint": "Fetch, Heartbeat, Metadata, ack, deliver…",
    "live.empty": "Waiting for traffic. Connect a client or publish to a topic or queue and it shows up here.",
    "live.noHits": "Nothing matches the filters.",
    "live.headers": "Headers",
    "live.payload": "Payload",
    "live.details": "Details",
    "live.source": "source",
    "live.client": "client",
    "live.warning": "warning",
    "live.error": "error",
    "live.event": "event",
  },
);

export const MAX_ROWS = 1000;

/** Wartość nagłówka do wyświetlenia: tablice i obiekty (np. `x-death` AMQP) jako JSON, nie „[object Object]”. */
export function headerValue(v: unknown): string {
  return typeof v === "object" && v !== null ? JSON.stringify(v) : String(v);
}

export type LiveEntry = {
  seq: number;
  at: string;
  /** `message` = publikacja na kanał, `log` = zdarzenie brokera. */
  kind: "message" | "log";
  broker: "kafka" | "rabbit";
  channel: string;
  payload?: unknown;
  headers?: Record<string, unknown>;
  source?: string;
  key?: string | null;
  partition?: number | null;
  offset?: number | null;
  exchange?: string;
  routing_key?: string;
  level?: "debug" | "info" | "warning" | "error" | "critical";
  message?: string;
  client?: string;
  details?: Record<string, unknown>;
};

type Filters = { kind: string; broker: string; system: string; q: string; debug: boolean };

/** Filtr wpisu: rodzaj, broker (chipy), system kanału, szczegóły protokołu i tekst. */
export function matchesEntry(e: LiveEntry, f: Filters, systemOf: (e: LiveEntry) => string): boolean {
  if (f.kind === t("live.kindMessages") && e.kind === "log") return false;
  if (f.kind === t("live.kindEvents") && e.kind !== "log") return false;
  if (e.kind === "log" && e.level === "debug" && !f.debug) return false;
  if (f.broker === t("nav.topics") && e.broker !== "kafka") return false;
  if (f.broker === t("nav.queues") && e.broker !== "rabbit") return false;
  if (f.system !== t("live.all")) {
    const sys = systemOf(e);
    if (f.system === t("live.none") ? sys !== "" : sys !== f.system) return false;
  }
  const needle = f.q.trim().toLowerCase();
  if (!needle) return true;
  const hay = [
    e.channel,
    e.key ?? "",
    e.routing_key ?? "",
    e.source ?? "",
    e.message ?? "",
    tLogMessage(e.message ?? ""),
    e.client ?? "",
    e.kind === "log" ? JSON.stringify(e.details ?? {}) : JSON.stringify(e.payload),
  ];
  return hay.join(" ").toLowerCase().includes(needle);
}

/** Dokłada nowe wpisy (bez duplikatów po `seq`), najnowsze na górze, z limitem. */
export function mergeEntries(current: LiveEntry[], incoming: LiveEntry[]): LiveEntry[] {
  const top = current[0]?.seq ?? 0;
  const fresh = incoming.filter((e) => e.seq > top).sort((a, b) => b.seq - a.seq);
  return fresh.length ? [...fresh, ...current].slice(0, MAX_ROWS) : current;
}

function clock(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const pad = (n: number, w = 2) => String(n).padStart(w, "0");
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}.${pad(d.getMilliseconds(), 3)}`;
}

function preview(payload: unknown): string {
  const text = typeof payload === "string" ? payload : JSON.stringify(payload) ?? "";
  return text.length > 200 ? `${text.slice(0, 200)}…` : text;
}

type Status = "connecting" | "live" | "offline";

function useLiveStream(onEntries: (rows: LiveEntry[]) => void): Status {
  const [status, setStatus] = useState<Status>("connecting");
  const handler = useRef(onEntries);
  handler.current = onEntries;
  useEffect(() => {
    if (typeof EventSource === "undefined") {
      setStatus("offline");
      return;
    }
    const es = new EventSource("/api/live/stream");
    es.onopen = () => setStatus("live");
    es.onerror = () => setStatus(es.readyState === EventSource.CLOSED ? "offline" : "connecting");
    es.onmessage = (ev: MessageEvent<string>) => {
      try {
        const entry = JSON.parse(ev.data) as LiveEntry;
        handler.current([{ ...entry, kind: entry.kind ?? "message" }]);
      } catch {
        /* uszkodzona ramka — pomijamy */
      }
    };
    return () => es.close();
  }, []);
  return status;
}

/** Mapa kanał → system z list tematów i kolejek (link i filtr systemu). */
function useChannelSystems(): Record<string, string> {
  const [map, setMap] = useState<Record<string, string>>({});
  useEffect(() => {
    type Row = { slug: string; system: string };
    const take = (prefix: string) => (rows: Row[] | null) =>
      setMap((m) => {
        const next = { ...m };
        for (const r of Array.isArray(rows) ? rows : []) next[`${prefix}:${r.slug}`] = r.system ?? "";
        return next;
      });
    void api<Row[]>("/api/topics").then(take("kafka")).catch(() => undefined);
    void api<Row[]>("/api/queues").then(take("rabbit")).catch(() => undefined);
  }, []);
  return map;
}

export function LivePage() {
  const [rows, setRows] = useState<LiveEntry[]>([]);
  const [pending, setPending] = useState<LiveEntry[]>([]);
  const [paused, setPaused] = useState(false);
  const [open, setOpen] = useState<Set<number>>(new Set());
  const [kind, setKind] = useState(t("live.kindAll"));
  const [broker, setBroker] = useState(t("live.all"));
  const [system, setSystem] = useState(t("live.all"));
  const [debug, setDebug] = useState(false);
  const [q, setQ] = useState("");
  const pausedRef = useRef(paused);
  pausedRef.current = paused;
  const systems = useChannelSystems();
  const known = (e: LiveEntry) => `${e.broker}:${e.channel}` in systems;
  const systemOf = (e: LiveEntry) => systems[`${e.broker}:${e.channel}`] ?? "";

  const status = useLiveStream((incoming) => {
    if (pausedRef.current) setPending((p) => [...p, ...incoming].slice(-MAX_ROWS));
    else setRows((r) => mergeEntries(r, incoming));
  });

  const resume = () => {
    setRows((r) => mergeEntries(r, pending));
    setPending([]);
    setPaused(false);
  };
  const toggle = (seq: number) =>
    setOpen((s) => {
      const next = new Set(s);
      if (next.has(seq)) next.delete(seq);
      else next.add(seq);
      return next;
    });

  const knownSystems = [...new Set(rows.map(systemOf).filter(Boolean))].sort();
  const systemOptions = [
    t("live.all"),
    ...(rows.some((e) => !systemOf(e)) ? [t("live.none")] : []),
    ...knownSystems,
  ];
  const shown = rows.filter((e) => matchesEntry(e, { kind, broker, system, q, debug }, systemOf));
  // „nic nie pasuje” tylko przy filtrze ustawionym przez użytkownika; sama ukryta rutyna protokołu to dalej „czekam na ruch”
  const filtered =
    q.trim() !== "" || kind !== t("live.kindAll") || broker !== t("live.all") || system !== t("live.all");
  const statusBadge = paused ? (
    <Badge tone="amber">
      {t("live.paused")}
      {pending.length > 0 && ` · ${pending.length} ${t("live.newCount")}`}
    </Badge>
  ) : status === "live" ? (
    <Badge tone="green">
      <span className="mr-1 inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-tint-green" />
      {t("live.on")}
    </Badge>
  ) : (
    <Badge tone={status === "offline" ? "rose" : "neutral"}>
      {t(status === "offline" ? "live.offline" : "live.connecting")}
    </Badge>
  );

  return (
    <Page
      actions={
        <>
          {statusBadge}
          {paused ? (
            <Button icon="check" onClick={resume}>
              {t("live.resume")}
            </Button>
          ) : (
            <Button onClick={() => setPaused(true)}>{t("live.pause")}</Button>
          )}
          <Button
            variant="ghost"
            icon="trash"
            onClick={() => {
              setRows([]);
              setPending([]);
              setOpen(new Set());
            }}
          >
            {t("live.clear")}
          </Button>
        </>
      }
    >
      <div className="mb-4 flex flex-wrap items-end gap-4">
        <div className="w-full max-w-md">
          <Field label={t("live.search")} value={q} onChange={setQ} />
        </div>
        <ChipsSelect
          label={t("live.kind")}
          options={[t("live.kindAll"), t("live.kindMessages"), t("live.kindEvents")]}
          value={kind}
          onSelect={setKind}
        />
        <ChipsSelect
          label={t("live.broker")}
          options={[t("live.all"), t("nav.topics"), t("nav.queues")]}
          value={broker}
          onSelect={setBroker}
        />
        {systemOptions.length > 2 && (
          <ChipsSelect label={t("live.system")} options={systemOptions} value={system} onSelect={setSystem} />
        )}
        {kind !== t("live.kindMessages") && (
          <div className="w-64">
            <SwitchField label={t("live.debug")} hint={t("live.debugHint")} checked={debug} onChange={setDebug} />
          </div>
        )}
      </div>
      {shown.length === 0 ? (
        <EmptyState label={filtered ? t("live.noHits") : t("live.empty")} icon="live" />
      ) : (
        <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line bg-surface font-mono text-xs">
          {shown.map((e) => (
            <LiveRow
              key={e.seq}
              entry={e}
              system={systemOf(e)}
              linkable={known(e)}
              open={open.has(e.seq)}
              onToggle={() => toggle(e.seq)}
            />
          ))}
        </ul>
      )}
    </Page>
  );
}

function LevelBadge(props: { level?: string }) {
  if (props.level === "warning") return <Badge tone="amber">{t("live.warning")}</Badge>;
  if (props.level === "error" || props.level === "critical") return <Badge tone="rose">{t("live.error")}</Badge>;
  return <Badge>{t("live.event")}</Badge>;
}

function LiveRow(props: {
  entry: LiveEntry;
  system: string;
  linkable: boolean;
  open: boolean;
  onToggle: () => void;
}) {
  const e = props.entry;
  const kafka = e.broker === "kafka";
  const isLog = e.kind === "log";
  const where = isLog
    ? (e.client ?? "")
    : kafka
      ? `p${e.partition ?? 0}@${e.offset ?? 0}${e.key ? ` key=${e.key}` : ""}`
      : `${e.exchange ? `${e.exchange} → ` : ""}${e.routing_key ?? ""}`;
  const link = `/${kafka ? "tematy" : "kolejki"}/${encodeURIComponent(e.channel)}`;
  const headers = Object.entries(e.headers ?? {});
  const details = Object.entries(e.details ?? {});
  const message = tLogMessage(e.message ?? "");
  const muted = isLog && e.level === "debug";
  const tone =
    e.level === "error" || e.level === "critical" ? "text-danger" : e.level === "warning" ? "text-tint-amber" : "";
  return (
    <li className={muted ? "opacity-70" : ""}>
      <button
        type="button"
        aria-expanded={props.open}
        onClick={props.onToggle}
        className="flex w-full flex-wrap items-baseline gap-x-3 gap-y-1 px-3 py-2 text-left hover:bg-raised sm:flex-nowrap"
      >
        <span className="shrink-0 text-muted">{clock(e.at)}</span>
        <span className="flex shrink-0 gap-1 font-sans">
          <Badge tone={kafka ? "violet" : "amber"}>{t(kafka ? "nav.topics" : "nav.queues")}</Badge>
          {isLog && <LevelBadge level={e.level} />}
        </span>
        {isLog ? (
          <>
            <span className={`min-w-0 flex-1 truncate ${tone || "text-ink"}`}>{message}</span>
            <span className="shrink-0 truncate text-muted sm:max-w-[30%]">{where}</span>
          </>
        ) : (
          <>
            <span className="shrink-0 font-medium text-ink">{e.channel}</span>
            <span className="shrink-0 text-muted">{where}</span>
            <span className="min-w-0 flex-1 truncate text-ink/80">{preview(e.payload)}</span>
          </>
        )}
      </button>
      {props.open && (
        <div className="space-y-2 border-t border-line bg-bg px-3 py-3">
          <div className="flex flex-wrap gap-x-4 gap-y-1 font-sans text-muted">
            {e.channel &&
              (props.linkable || !isLog ? (
                <Link to={link} className="text-accent hover:underline">
                  {e.channel}
                </Link>
              ) : (
                <span>{e.channel}</span>
              ))}
            {props.system && <span>{props.system}</span>}
            {e.source && (
              <span>
                {t("live.source")}: {e.source}
              </span>
            )}
            {isLog && e.client && (
              <span>
                {t("live.client")}: {e.client}
              </span>
            )}
          </div>
          {isLog ? (
            <>
              <div className="whitespace-pre-wrap break-all">{message}</div>
              {details.length > 0 && (
                <div>
                  <div className="mb-1 font-sans text-[11px] uppercase tracking-wide text-muted">{t("live.details")}</div>
                  <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-all">
                    {JSON.stringify(e.details, null, 2)}
                  </pre>
                </div>
              )}
            </>
          ) : (
            <>
              {headers.length > 0 && (
                <div>
                  <div className="mb-1 font-sans text-[11px] uppercase tracking-wide text-muted">{t("live.headers")}</div>
                  {headers.map(([k, v]) => (
                    <div key={k}>
                      <span className="text-muted">{k}:</span> {headerValue(v)}
                    </div>
                  ))}
                </div>
              )}
              <div>
                <div className="mb-1 font-sans text-[11px] uppercase tracking-wide text-muted">{t("live.payload")}</div>
                <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-all">
                  {JSON.stringify(e.payload, null, 2)}
                </pre>
              </div>
            </>
          )}
        </div>
      )}
    </li>
  );
}
