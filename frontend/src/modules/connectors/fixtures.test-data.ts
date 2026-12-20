/** Dane testowe łącznika v2 i atrapa backendu wspólne dla testów ekranów łącznika. */

import { mockFetch } from "../../test/utils";

export const CONN = {
  id: "c1",
  slug: "crm",
  name: "CRM",
  description: "",
  folder: "",
  enabled: true,
  version: 1,
  exposed: {
    services: [
      {
        id: "s1",
        slug: "klient",
        name: "Klient",
        kind: "rest",
        operations: [
          {
            id: "ex1",
            name: "Utworzenie klienta",
            method: "POST",
            path: "/customers",
            request: { FirstName: "Jan" },
            errors: [{ id: "b404", name: "Nie ma klienta", status: "404", body: {} }],
          },
          { id: "ex2", name: "Pobranie klienta", method: "GET", path: "/customers/{id}", errors: [] },
        ],
      },
    ],
  },
  target: {
    systems: [{ id: "sys1", name: "Bank główny", base_url: "http://bank.local", credential_id: "" }],
    services: [
      {
        id: "t1",
        system: "sys1",
        slug: "bank",
        name: "Bank",
        kind: "rest",
        operations: [
          { id: "tg1", name: "POST /customers", method: "POST", path: "/customers", errors: [{ id: "c404", name: "Not found", status: "404", body: {} }] },
          { id: "tg2", name: "GET /customers/{id}", method: "GET", path: "/customers/{id}", errors: [] },
        ],
      },
    ],
  },
  routes: [{ exposed_op: "ex1", target_op: "tg1", request_mapping: [{ target: "body.firstName", source: "request.body.FirstName" }], response_mapping: [], errors: [] }],
  timeout_ms: 10000,
  safer: { enabled: false, retry_interval_s: 60, max_attempts: 5 },
  warnings: [{ code: "connector.unrouted", path: "", message: "Operacja „Pobranie klienta” nie jest połączona z systemem docelowym.", operation: "ex2", mapping: "" }],
  last_run: { status: "ok", outcome: "ok", started_at: "2026-11-30T10:00:00" },
};

export const STEPS = [
  { step: "input", data: { body: { FirstName: "Jan" } } },
  { step: "request_mapping", payload: { body: { firstName: "Jan" } } },
  { step: "target", attempt: 1, outcome: "ok", status: 201, duration_ms: 5, body: { id: "7" } },
  { step: "output", status: 201, body: { Id: "7" } },
];
const RUN = { id: "r1", started_at: "2026-11-30T10:00:00", status: "ok", outcome: "ok", http_status: 201, duration_ms: 12, source: "rest", steps: STEPS };

export const SAFER = [
  { id: "s1", operation: "ex1", source: "kafka", channel: "zam-in", correlation_id: "k-1", message: {}, state: "failed", attempts: 5, last_error: "connection: refused", created_at: "2026-12-20T10:00:00Z", last_attempt_at: "2026-12-20T10:05:00Z", next_attempt_at: null },
  { id: "s2", operation: "ex1", source: "kafka", channel: "zam-in", correlation_id: "k-2", message: {}, state: "pending", attempts: 1, last_error: "timeout", created_at: "2026-12-20T10:01:00Z", last_attempt_at: "2026-12-20T10:01:00Z", next_attempt_at: "2026-12-20T10:06:00Z" },
];

export function backend() {
  let current: Record<string, unknown> = structuredClone(CONN);
  return mockFetch((url, init) => {
    const method = init?.method ?? "GET";
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
    if (url.startsWith("/api/folders")) return { status: 200, body: [] };
    if (url === "/api/credentials") return { status: 200, body: [{ id: "k1", name: "Bank API", kind: "bearer", used_by: [] }] };
    if (url === "/api/connectors" && method === "POST") return { status: 201, body: { ...CONN, ...body, slug: "nowy" } };
    if (url === "/api/connectors") return { status: 200, body: [CONN] };
    if (url.endsWith("/contract"))
      return { status: 200, body: { enabled: true, operations: { ex1: { operation: "ex1", kind: "rest", label: "POST /customers", method: "POST", url: "http://pc:8300/connect/crm/klient/customers" } } } };
    if (url === "/api/connectors/crm" && method === "PATCH") {
      current = { ...current, ...body };
      return { status: 200, body: current };
    }
    if (url === "/api/connectors/crm") return { status: 200, body: current };
    if (url === "/api/connectors/crm/test/ex1") return { status: 200, body: { status: 201, body: { Id: "7" }, outcome: "ok", steps: STEPS } };
    if (url === "/api/connectors/crm/safer") return { status: 200, body: SAFER };
    if (url.startsWith("/api/connectors/crm/safer/") && method === "DELETE") return { status: 204, body: null };
    if (url.endsWith("/retry")) return { status: 200, body: { delivered: false, entry: SAFER[0] } };
    if (url.startsWith("/api/connectors/crm/runs")) return { status: 200, body: [RUN] };
    return { status: 404, body: {} };
  });
}

export function patches(calls: { url: string; init?: RequestInit }[]): Record<string, unknown>[] {
  return calls.filter((c) => c.init?.method === "PATCH").map((c) => JSON.parse(String(c.init?.body)) as Record<string, unknown>);
}
