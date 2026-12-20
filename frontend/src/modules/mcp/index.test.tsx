import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { clientConfig, handover, McpCard, type McpServer } from ".";
import { ConnectorPage } from "../connectors";
import { SystemDetailPage } from "../systems";
import { mockFetch, renderApp } from "../../test/utils";

const SERVER: McpServer = {
  enabled: false,
  url: "http://pc:8300/mcp/system/sklep",
  groups: [
    {
      key: "service:towar",
      label: "towar",
      kind: "rest",
      enabled: true,
      tools: [{ name: "towar_post_towar", description: "POST /towar" }],
    },
    { key: "queue:zamowienia", label: "zamowienia", kind: "queue", enabled: true, tools: [{ name: "send_zamowienia", description: "" }] },
  ],
  headers: [{ name: "X-Key", values: ["klucz-1"] }],
};
const SYSTEM = { id: "s1", slug: "sklep", name: "Sklep", description: "", folder: "" };
const CONNECTOR = {
  id: "c1",
  slug: "crm",
  name: "CRM",
  enabled: false,
  exposed: { services: [] },
  safer: { enabled: false, retry_interval_s: 60, max_attempts: 5 },
  target: { systems: [], services: [] },
  routes: [],
  warnings: [],
};

/** Backend z jednym serwerem MCP, który pamięta włączenie. */
function backend(extra: Record<string, unknown> = {}) {
  let enabled = false;
  let excluded: string[] = [];
  return mockFetch((url, init) => {
    const groups = SERVER.groups.map((g) => ({ ...g, enabled: !excluded.includes(g.key) }));
    if (url.startsWith("/api/mcp/")) return { status: 200, body: { ...SERVER, enabled, groups } };
    if (init?.method === "PUT" || init?.method === "PATCH") {
      const body = JSON.parse(String(init.body)) as { mcp_enabled?: boolean; mcp_excluded?: string[] };
      enabled = body.mcp_enabled ?? enabled;
      excluded = body.mcp_excluded ?? excluded;
      return { status: 200, body: {} };
    }
    return url in extra ? { status: 200, body: extra[url] } : { status: 200, body: [] };
  });
}

describe("serwer MCP", () => {
  it("włącza i wyłącza, pokazuje adres i narzędzia", async () => {
    const calls = backend();
    renderApp(<McpCard kind="system" slug="sklep" />);
    const toggle = await screen.findByRole("switch", { name: "Udostępnij jako serwer MCP" });
    expect(toggle).not.toBeChecked();
    expect(screen.queryByText(SERVER.url)).not.toBeInTheDocument();
    expect(screen.getByText("towar_post_towar")).toBeInTheDocument();
    await userEvent.click(toggle);
    expect(await screen.findByText(SERVER.url)).toBeInTheDocument();
    const put = calls.find((c) => c.init?.method === "PUT");
    expect(put?.url).toBe("/api/systems/sklep");
    await userEvent.click(toggle);
    await waitFor(() => expect(screen.queryByText(SERVER.url)).not.toBeInTheDocument());
  });

  it("włącza i wyłącza każdą usługę osobno", async () => {
    const calls = backend();
    renderApp(<McpCard kind="system" slug="sklep" />);
    const service = await screen.findByRole("switch", { name: "Wystaw towar" });
    const queue = screen.getByRole("switch", { name: "Wystaw zamowienia" });
    const sent = () => JSON.parse(String(calls.filter((c) => c.init?.method === "PUT").at(-1)?.init?.body));
    await userEvent.click(service);
    expect(service).not.toBeChecked();
    expect(queue).toBeChecked();
    await waitFor(() => expect(sent()).toEqual({ mcp_excluded: ["service:towar"] }));
    await userEvent.click(screen.getByRole("button", { name: "Wyłącz wszystkie" }));
    await waitFor(() => expect(sent()).toEqual({ mcp_excluded: ["service:towar", "queue:zamowienia"] }));
    await userEvent.click(screen.getByRole("button", { name: "Włącz wszystkie" }));
    await waitFor(() => expect(sent()).toEqual({ mcp_excluded: [] }));
    expect(service).toBeChecked();
  });

  it("komplet informacji ma adres, nagłówki, konfigurację i tylko włączone narzędzia", () => {
    expect(JSON.parse(clientConfig("sklep", SERVER))).toEqual({
      mcpServers: { "freerest-sklep": { type: "http", url: SERVER.url, headers: { "X-Key": "klucz-1" } } },
    });
    const groups = SERVER.groups.map((g) => ({ ...g, enabled: g.kind === "rest" }));
    const text = handover("sklep", { ...SERVER, groups });
    for (const part of [SERVER.url, "- X-Key: klucz-1", "- towar_post_towar: POST /towar"]) expect(text).toContain(part);
    expect(text).not.toContain("send_zamowienia");
  });

  it("kopiuje komplet jednym przyciskiem", async () => {
    const user = userEvent.setup();
    backend();
    renderApp(<McpCard kind="system" slug="sklep" />);
    await user.click(await screen.findByRole("switch", { name: "Udostępnij jako serwer MCP" }));
    await user.click(await screen.findByRole("button", { name: "Kopiuj komplet informacji" }));
    const copied = await navigator.clipboard.readText();
    expect(copied).toContain(SERVER.url);
    expect(copied).toContain("send_zamowienia");
  });

  it("jest na ekranie systemu", async () => {
    backend({ "/api/systems/sklep": SYSTEM, "/api/systems/sklep/access": null });
    renderApp(<SystemDetailPage />, "/systemy/sklep", "/systemy/:sysSlug");
    expect(await screen.findByRole("switch", { name: "Udostępnij jako serwer MCP" })).toBeInTheDocument();
  });

  it("jest na ekranie łącznika, zapisuje PATCH i ostrzega o wyłączonym łączniku", async () => {
    const calls = backend({ "/api/connectors/crm": CONNECTOR, "/api/connectors/crm/contract": { operations: {} } });
    renderApp(<ConnectorPage />, "/lacznik/crm", "/lacznik/:slug");
    await userEvent.click(await screen.findByRole("switch", { name: "Udostępnij jako serwer MCP" }));
    expect(await screen.findByText(/serwer MCP nie odpowiada/)).toBeInTheDocument();
    expect(calls.find((c) => c.init?.method === "PATCH")?.url).toBe("/api/connectors/crm");
  });
});
