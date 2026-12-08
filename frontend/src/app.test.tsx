/** Test przeklikowy: od listy systemów do wywołania mocka w testerze. */

import { describe, expect, it } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import App from "./App";
import { mockFetch } from "./test/utils";

type Row = Record<string, unknown>;

/** Slug tak jak w backendzie: małe litery, bez polskich znaków, ogranicznik „-”. */
const slug = (s: string) =>
  s
    .toLowerCase()
    .replace(/ł/g, "l")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");

/** Atrapa backendu w pamięci: te same adresy i kształty co w FastAPI. */
function fakeApi() {
  const systems: Row[] = [];
  const services: Row[] = [];
  const endpoints: Row[] = [];
  let n = 0;
  const id = () => `id${++n}`;
  const handler = (url: string, init?: RequestInit): { status: number; body: unknown } => {
    const method = (init?.method ?? "GET").toUpperCase();
    const body = (init?.body ? JSON.parse(String(init.body)) : {}) as Row;
    const [address] = url.split("?");
    const seg = address.replace(/^\/api\//, "").split("/");
    if (seg[0] === "folders") return { status: 200, body: [] };
    if (seg[0] === "systems" && seg.length === 1 && method === "GET")
      return { status: 200, body: systems };
    if (seg[0] === "systems" && seg.length === 1 && method === "POST") {
      const s = {
        id: id(),
        slug: slug(String(body.name)),
        name: String(body.name),
        description: String(body.description ?? ""),
        folder: "",
      };
      systems.push(s);
      return { status: 200, body: s };
    }
    if (seg[0] === "systems" && seg.length === 2 && method === "GET") {
      const s = systems.find((x) => x.slug === seg[1]);
      return s
        ? { status: 200, body: s }
        : { status: 404, body: { error: { code: "systems.not_found", message: "brak" } } };
    }
    if (seg[0] === "systems" && seg.length === 3 && seg[2] === "services" && method === "GET")
      return { status: 200, body: services.filter((x) => x.system === seg[1]) };
    if (seg[0] === "systems" && seg.length === 3 && seg[2] === "services" && method === "POST") {
      const s = {
        id: id(),
        system: seg[1],
        slug: slug(String(body.slug)),
        type: String(body.type ?? "rest"),
        description: "",
        delay: "",
        fault_enabled: false,
        fault_status: 503,
        fault_code: "service.unavailable",
        fault_message: "Usługa niedostępna",
        auth_fault_enabled: false,
        auth_fault_status: 401,
        auth_fault_code: "auth.unavailable",
        auth_fault_message: "Brak autoryzacji",
      };
      services.push(s);
      return { status: 200, body: s };
    }
    if (seg[0] === "systems" && seg.length === 3 && seg[2] === "access") {
      const system = systems.find((x) => x.slug === seg[1]);
      return {
        status: 200,
        body: {
          system: system ?? {},
          services: services
            .filter((x) => x.system === seg[1])
            .map((x) => ({
              slug: x.slug,
              type: x.type,
              base_url: `${x.type === "soap" ? "/soap/" : "/mock/"}${seg[1]}/${x.slug}`,
              endpoints: endpoints
                .filter((e) => e.service_id === x.id)
                .map((e) => ({
                  id: e.id,
                  method: e.method,
                  path: e.path,
                  url:
                    x.type === "soap"
                      ? `/soap/${seg[1]}/${x.slug}`
                      : `/mock/${seg[1]}/${x.slug}${e.path}`,
                  auth_header: "",
                  auth_expected: "",
                  publish_topic: "",
                  publish_queue: "",
                })),
            })),
          topics: [],
          queues: [],
        },
      };
    }
    if (seg[0] === "services" && seg.length === 2 && method === "PUT") {
      const found = services.find((x) => x.id === seg[1]);
      if (!found) return { status: 404, body: { error: { code: "x", message: "brak" } } };
      Object.assign(found, body);
      return { status: 200, body: found };
    }
    if (seg[0] === "services" && seg.length === 3 && seg[2] === "endpoints" && method === "GET")
      return { status: 200, body: endpoints.filter((x) => x.service_id === seg[1]) };
    if (seg[0] === "services" && seg.length === 3 && seg[2] === "endpoints" && method === "POST") {
      const service = services.find((x) => x.id === seg[1]);
      if (!service) return { status: 404, body: { error: { code: "x", message: "brak" } } };
      let path = String(body.path ?? "").trim();
      if (service.type !== "soap" && path && !path.startsWith("/")) path = `/${path}`;
      if (!path) return { status: 400, body: { error: { code: "app.validation", issues: [] } } };
      const epMethod = String(body.method ?? "POST").toUpperCase();
      const clash = endpoints.some(
        (e) =>
          e.service_id === service.id &&
          e.path === path &&
          (service.type === "soap" || e.method === epMethod),
      );
      if (clash)
        return { status: 409, body: { error: { code: "systems.path_taken", message: "już jest" } } };
      const e = {
        id: id(),
        service_id: seg[1],
        method: epMethod,
        path,
        spec: (body.spec ?? {}) as Row,
      };
      endpoints.push(e);
      return { status: 200, body: e };
    }
    if (seg[0] === "endpoints" && seg.length === 2 && method === "GET") {
      const e = endpoints.find((x) => x.id === seg[1]);
      return e
        ? { status: 200, body: e }
        : { status: 404, body: { error: { code: "systems.not_found", message: "brak" } } };
    }
    if (seg[0] === "endpoints" && seg.length === 2 && method === "PUT") {
      const found = endpoints.find((x) => x.id === seg[1]);
      if (!found) return { status: 404, body: { error: { code: "x", message: "brak" } } };
      found.method = String(body.method ?? found.method);
      found.path = String(body.path ?? found.path);
      if (body.spec !== undefined) found.spec = body.spec as Row;
      return { status: 200, body: found };
    }
    if (address.startsWith("/mock/")) {
      const [, , systemSlug, serviceSlug, ...rest] = address.split("/");
      const service = services.find((x) => x.system === systemSlug && x.slug === serviceSlug);
      const e = endpoints.find(
        (x) => x.service_id === service?.id && `/${rest.join("/")}` === x.path,
      );
      if (!service || !e)
        return { status: 404, body: { error: { code: "service.endpoint_not_found" } } };
      const spec = e.spec as { success?: { status?: number; body?: unknown } };
      return { status: spec.success?.status ?? 200, body: spec.success?.body ?? {} };
    }
    return { status: 404, body: { error: { code: "test.unhandled", message: address } } };
  };
  mockFetch(handler);
}
function renderAt(route: string) {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <App />
    </MemoryRouter>,
  );
}

describe("przeklikanie aplikacji", () => {
  it("dodaje system, usługę i endpoint, a potem wywołuje go w testerze", async () => {
    fakeApi();
    renderAt("/systemy");
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Dodaj system" })).toBeInTheDocument(),
    );
    // 1. system z okna
    await userEvent.click(screen.getByRole("button", { name: "Dodaj system" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Nazwa systemu" }), "Kamienica");
    await userEvent.click(screen.getAllByRole("button", { name: "Dodaj system" }).at(-1)!);
    await waitFor(() =>
      expect(screen.getByRole("link", { name: /Kamienica/ })).toBeInTheDocument(),
    );
    // 2. usługa w systemie
    await userEvent.click(screen.getByRole("link", { name: /Kamienica/ }));
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: "Nazwa systemu" })).toHaveValue("Kamienica"),
    );
    await userEvent.click(screen.getByRole("button", { name: "Dodaj usługę REST" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Nazwa usługi" }), "domofon");
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Dodaj usługę REST" }));
    await waitFor(() =>
      expect(screen.getByRole("link", { name: /domofon/ })).toBeInTheDocument(),
    );
    // 3. endpoint w usłudze: jedno kliknięcie tworzy go i otwiera edytor
    await userEvent.click(screen.getByRole("link", { name: /domofon/ }));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Dodaj endpoint" })).toBeInTheDocument(),
    );
    await userEvent.click(screen.getByRole("button", { name: "Dodaj endpoint" }));
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "Endpoint" })).toBeInTheDocument(),
    );
    expect(screen.getByRole("textbox", { name: "Ścieżka" })).toHaveValue("/nowy");
    // 4. w edytorze: metoda, ścieżka, status i ciało odpowiedzi
    await userEvent.click(screen.getByRole("radio", { name: "GET" }));
    await userEvent.clear(screen.getByRole("textbox", { name: "Ścieżka" }));
    await userEvent.keyboard("/witanie");
    await userEvent.clear(screen.getByRole("textbox", { name: "Status" }));
    await userEvent.keyboard("201");
    const bodyField = screen.getByRole("textbox", { name: "Ciało JSON" });
    await userEvent.clear(bodyField);
    await userEvent.paste('{ "witaj": "cześć" }');
    await userEvent.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(screen.getByText("GET /witanie")).toBeInTheDocument());
    // 5. wraca do usługi i wywołuje mocka w testerze
    await userEvent.click(screen.getByRole("link", { name: "domofon" }));
    // endpoint doszedł po starcie ekranu, a tester i tak go wybiera
    await waitFor(() =>
      expect(screen.getByRole("radio", { name: "GET /witanie" })).toBeChecked(),
    );
    await userEvent.click(screen.getByRole("button", { name: "Wykonaj" }));
    await waitFor(() => expect(screen.getByText(/cześć/)).toBeInTheDocument());
    expect(screen.getByText(/^201 \(/)).toBeInTheDocument();
  }, 20000);
});

