/** Klient API: JSON, format błędu {"error": {code, message, issues?}}. */

import { t } from "./i18n";

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly issues: string[];

  constructor(status: number, code: string, message: string, issues: string[] = []) {
    super(message);
    this.code = code;
    this.status = status;
    this.issues = issues;
  }
}

/** Komunikat dla człowieka: treść błędu z serwera i, jeśli są, konkretne problemy (np. które pole i czemu). */
export function apiMessage(e: unknown): string {
  if (!(e instanceof ApiError)) return t("api.failed");
  const issues = e.issues.filter((i) => i && !e.message.includes(i));
  return issues.length ? `${e.message} ${issues.join("; ")}` : e.message;
}

/** `fetch`, który nie rzuca surowym TypeErrorem: brak serwera to komunikat, nie pusty ekran. */
async function call(path: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(path, init);
  } catch {
    throw new ApiError(
      0,
      "api.offline",
      t("api.offline"),
    );
  }
}

async function readBody(res: Response): Promise<unknown> {
  const text = await res.text();
  if (text === "") return null;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

/** Odpowiedź bez naszego formatu błędu (np. 404 z FastAPI, gdy backend jest w starszej wersji niż UI,
 * albo błąd proxy): komunikat mówi, co i gdzie, zamiast samego „Błąd usługi”. */
function foreignError(res: Response, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  let where = "";
  try {
    where = res.url ? ` — ${new URL(res.url).pathname}` : "";
  } catch {
    where = "";
  }
  if (res.status === 404)
    return `${t("api.notFound")} (HTTP 404${where}). ${t("api.restart")}`;
  const reason = typeof detail === "string" ? detail : res.statusText || t("api.error");
  return `${reason} (HTTP ${res.status}${where})`;
}

/** Ciało JSON albo tekst; nieudana odpowiedź zamieniona na ApiError z kodem i komunikatem. */
async function parse(res: Response): Promise<unknown> {
  const body = await readBody(res);
  if (!res.ok) {
    const err = (body as { error?: { code?: string; message?: string; issues?: string[] } })?.error;
    throw new ApiError(
      res.status,
      err?.code ?? "api.unknown",
      err?.message ?? foreignError(res, body),
      err?.issues ?? [],
    );
  }
  return body;
}

export async function api<T>(path: string, init?: { method?: string; json?: unknown }): Promise<T> {
  const res = await call(path, {
    method: init?.method ?? "GET",
    headers: init?.json !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: init?.json !== undefined ? JSON.stringify(init.json) : undefined,
  });
  return (await parse(res)) as T;
}

/** Wysłanie pliku jako surowego ciała żądania. */
export async function apiUpload<T>(path: string, file: Blob): Promise<T> {
  const res = await call(path, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: file,
  });
  return (await parse(res)) as T;
}

/** Surowe wywołanie mocka (Tester): status i ciało zawsze do pokazania, także przy błędzie. */
export async function rawCall(
  path: string,
  init?: { method?: string; json?: unknown; xml?: string; headers?: Record<string, string> },
): Promise<{ status: number; body: unknown; latencyMs: number }> {
  const started = performance.now();
  const headers = { ...init?.headers };
  const method = (init?.method ?? "GET").toUpperCase();
  let body: BodyInit | undefined;
  // fetch odrzuca ciało przy GET i HEAD (TypeError), więc tester pomija je zamiast zgłaszać brak połączenia
  if (method === "GET" || method === "HEAD") {
    // bez ciała
  } else if (init?.xml !== undefined) {
    headers["content-type"] = "text/xml; charset=utf-8";
    body = init.xml;
  } else if (init?.json !== undefined) {
    headers["content-type"] = "application/json";
    body = JSON.stringify(init.json);
  }
  try {
    const res = await call(path, { method, headers, body });
    const parsed = await readBody(res);
    return { status: res.status, body: parsed, latencyMs: Math.round(performance.now() - started) };
  } catch (e) {
    return {
      status: 0,
      body: { error: { code: "api.offline", message: apiMessage(e) } },
      latencyMs: Math.round(performance.now() - started),
    };
  }
}

