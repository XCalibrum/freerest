/** Typy łącznika v2 (R20): usługi i operacje „Wystawiasz” (B) i „System docelowy” (C), połączenia operacji. */

import { t } from "../../shared/i18n";

export type ChannelKind = "rest" | "soap" | "kafka" | "rabbit";
export type Side = "exposed" | "target";
export const KINDS: ChannelKind[] = ["rest", "soap", "kafka", "rabbit"];
export const KIND_LABEL: Record<ChannelKind, string> = {
  rest: "REST",
  soap: "SOAP",
  get kafka() {
    return t("nav.topics");
  },
  get rabbit() {
    return t("nav.queues");
  },
};
export const METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "QUERY"];
/** Błędy techniczne C: zawsze dostępne jako źródło mapowania błędu. */
export const TECHNICAL = ["timeout", "connection", "other"] as const;

export type Rule = Record<string, unknown>;
export type Issue = { code: string; path: string; message: string; mapping?: string; operation?: string };

export type ErrorDef = { id: string; name: string; status: string; body: unknown; fault_code?: string };

export type Operation = Record<string, unknown> & {
  id: string;
  name: string;
  description?: string;
  request?: unknown;
  response?: unknown;
  errors: ErrorDef[];
  masked?: string[];
};

export type Service = Record<string, unknown> & {
  id: string;
  slug: string;
  name: string;
  kind: ChannelKind;
  operations: Operation[];
};

export type ErrorLink = { source: string; target: string; mapping: Rule[]; retry?: { count: number; backoff_ms: number } };

/** System docelowy: wspólny adres i poświadczenie jego usług. */
export type TargetSystem = { id: string; name: string; base_url: string; credential_id: string };

export type Xslt = { name: string; content: string };

export type Route = {
  request_xslt?: Xslt;
  response_xslt?: Xslt;
  exposed_op: string;
  target_op: string;
  request_mapping: Rule[];
  response_mapping: Rule[];
  errors: ErrorLink[];
};

export type SaferSettings = { enabled: boolean; retry_interval_s: number; max_attempts: number };

/** Komunikat odłożony przez safera: `pending` czeka na ponowienie, `failed` na decyzję człowieka. */
export type SaferEntry = {
  id: string;
  operation: string;
  source: "kafka" | "rabbit";
  channel: string;
  correlation_id: string;
  message: unknown;
  state: "pending" | "failed";
  attempts: number;
  last_error: string;
  created_at: string;
  last_attempt_at: string | null;
  next_attempt_at: string | null;
};

export type Connector = {
  id: string;
  slug: string;
  name: string;
  description: string;
  folder: string;
  enabled: boolean;
  version: number;
  exposed: { services: Service[] };
  target: { systems: TargetSystem[]; services: Service[] };
  routes: Route[];
  timeout_ms: number;
  safer: SaferSettings;
  warnings: Issue[];
  last_run: { status: string; outcome: string; started_at: string } | null;
};

export type Address = {
  operation: string;
  kind: ChannelKind;
  label: string;
  url?: string;
  method?: string;
  bootstrap?: string;
  topic?: string;
  queue?: string;
  reply_topic?: string;
  reply_queue?: string;
  soap_operation?: string;
  auth?: { header: string; value: string };
};
export type Contract = { enabled: boolean; operations: Record<string, Address> };

export type FieldSpec = {
  key: string;
  /** klucz etykiety, gdy inny niż `key` */
  label?: string;
  type?: "text" | "choice" | "switch" | "json" | "list";
  choices?: string[];
  /** pole widoczne tylko, gdy warunek na konfiguracji jest spełniony */
  when?: (cfg: Record<string, unknown>) => boolean;
};

const external = (cfg: Record<string, unknown>) => cfg.internal === false;

/** Pola usługi (wspólne dla jej operacji): adres, uwierzytelnienie, korelacja. */
export const SERVICE_FIELDS: Record<Side, Record<ChannelKind, FieldSpec[]>> = {
  exposed: {
    rest: [{ key: "auth.header" }, { key: "auth.expected" }],
    soap: [{ key: "namespace" }, { key: "soap_version", type: "choice", choices: ["1.1", "1.2"] }],
    kafka: [{ key: "correlation.header" }, { key: "correlation.field" }],
    rabbit: [{ key: "correlation.header" }, { key: "correlation.field" }],
  },
  target: {
    rest: [{ key: "base_url" }, { key: "headers", type: "json" }],
    soap: [{ key: "url", label: "base_url" }, { key: "namespace" }, { key: "soap_version", type: "choice", choices: ["1.1", "1.2"] }],
    kafka: [{ key: "internal", type: "switch" }, { key: "bootstrap", when: external }, { key: "headers", type: "json" }],
    rabbit: [{ key: "internal", type: "switch" }, { key: "url", when: external }],
  },
};

/** Pola operacji danego rodzaju. */
export const OPERATION_FIELDS: Record<Side, Record<ChannelKind, FieldSpec[]>> = {
  exposed: {
    rest: [{ key: "method", type: "choice", choices: METHODS }, { key: "path" }, { key: "query", type: "list" }],
    soap: [{ key: "operation" }],
    kafka: [{ key: "topic" }, { key: "reply_topic" }],
    rabbit: [{ key: "queue" }, { key: "reply_queue" }],
  },
  target: {
    rest: [{ key: "method", type: "choice", choices: METHODS }, { key: "path" }, { key: "query", type: "list" }],
    soap: [{ key: "operation" }, { key: "action" }],
    kafka: [{ key: "topic" }, { key: "key" }, { key: "reply_topic" }],
    rabbit: [{ key: "exchange" }, { key: "routing_key" }, { key: "reply_queue" }],
  },
};

/** Wartości startowe nowej operacji (wymagane pola rodzaju, żeby zapis przeszedł walidację). */
export function newOperation(side: Side, kind: ChannelKind, n: number): Record<string, unknown> {
  if (kind === "rest") return { method: "POST", path: `/operacja-${n}` };
  if (kind === "soap") return { operation: `Operacja${n}` };
  if (kind === "kafka") return { topic: `${side === "exposed" ? "wejscie" : "cel"}-${n}` };
  return side === "exposed" ? { queue: `wejscie-${n}` } : { routing_key: `cel-${n}` };
}

/** Nowy system docelowy. Id nadaje klient, bo usługi odwołują się do niego od razu. */
export function newSystem(n: number): TargetSystem {
  return { id: Math.random().toString(36).slice(2, 12), name: `System ${n}`, base_url: "http://localhost:8300", credential_id: "" };
}

/** Wartości startowe nowej usługi. Adres usługi docelowej domyślnie z systemu. */
export function newService(_side: Side, kind: ChannelKind, n: number): Record<string, unknown> {
  const base = { name: `${KIND_LABEL[kind]} ${n}`, kind, operations: [] };
  return base;
}

export function opLabel(kind: ChannelKind, op: Record<string, unknown>): string {
  if (kind === "rest") return `${String(op.method ?? "POST")} ${String(op.path ?? "/")}`;
  if (kind === "soap") return String(op.operation ?? "");
  return String(op.topic ?? op.queue ?? op.routing_key ?? op.exchange ?? "");
}

export function findOp(services: Service[], id: string): { service: Service; op: Operation } | null {
  for (const service of services) {
    const op = service.operations.find((o) => o.id === id);
    if (op) return { service, op };
  }
  return null;
}

export function getIn(obj: Record<string, unknown>, path: string): unknown {
  return path.split(".").reduce<unknown>((cur, key) => (cur && typeof cur === "object" ? (cur as Record<string, unknown>)[key] : undefined), obj);
}

export function setIn(obj: Record<string, unknown>, path: string, value: unknown): Record<string, unknown> {
  const [head, ...rest] = path.split(".");
  if (!head) return obj;
  if (rest.length === 0) {
    const copy = { ...obj };
    if (value === "" || value === undefined) delete copy[head];
    else copy[head] = value;
    return copy;
  }
  const inner = (obj[head] && typeof obj[head] === "object" ? obj[head] : {}) as Record<string, unknown>;
  const next = setIn(inner, rest.join("."), value);
  const copy = { ...obj };
  if (Object.keys(next).length === 0) delete copy[head];
  else copy[head] = next;
  return copy;
}
