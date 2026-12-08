import { describe, expect, it } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MapperPage } from ".";
import { mockFetch, renderApp } from "../../test/utils";

const node = (path: string, name: string, type = "string", required = false, children: unknown[] = [], is_array = false) => ({
  path,
  name,
  type,
  required,
  is_array,
  children,
});
const SRC = [
  node("FirstName", "FirstName"),
  node("LastName", "LastName"),
  node("Pesel__c", "Pesel__c"),
  node("Items", "Items", "array<object>", false, [node("Items[].Sku", "Sku")], true),
];
const DST = [
  node("first_name", "first_name", "string", true),
  node("last_name", "last_name"),
  node("pesel", "pesel", "string", true),
  node("lines", "lines", "array<object>", false, [node("lines[].sku", "sku")], true),
];
const ROUTE = { exposed_op: "ex1", target_op: "tg1", request_mapping: [], response_mapping: [], errors: [] };
const CONN = {
  id: "c1",
  slug: "crm",
  name: "CRM",
  exposed: { services: [] },
  target: { credential_id: "", services: [] },
  routes: [ROUTE],
  warnings: [],
};

type Call = { url: string; init?: RequestInit };

function backend(): Call[] {
  let current: Record<string, unknown> = { ...CONN };
  return mockFetch((url, init) => {
    const body = init?.body ? JSON.parse(String(init.body)) : {};
    if (url === "/api/connectors/crm" && init?.method === "PATCH") {
      current = { ...current, ...body };
      return { status: 200, body: current };
    }
    if (url === "/api/connectors/crm") return { status: 200, body: current };
    if (url === "/api/connectors/crm/mapping/ex1/zadanie") {
      const route = (current.routes as (typeof ROUTE)[])[0]!;
      return { status: 200, body: { sources: [{ prefix: "request.body", schema: { title: "SRC" } }], target: { title: "DST" }, rules: route.request_mapping } };
    }
    if (url === "/api/mapping/tree") return { status: 200, body: body.schema?.title === "SRC" ? SRC : DST };
    if (url === "/api/mapping/transforms")
      return { status: 200, body: [{ name: "upper", description: "", params: {} }, { name: "lookup", description: "", params: { table: { type: "object", required: true } } }] };
    if (url === "/api/mapping/preview") {
      const targets = (body.rules as { target?: string }[]).map((r) => r.target);
      const issues = targets.includes("pesel") ? [] : [{ code: "mapping.required_unmapped", path: "pesel", message: "Wymagane pole „pesel” nie ma reguły." }];
      return { status: 200, body: { result: { ok: true }, issues } };
    }
    return { status: 404, body: {} };
  });
}

const lastRules = (calls: Call[]) => {
  const patches = calls.filter((c) => c.init?.method === "PATCH");
  return JSON.parse(String(patches.at(-1)?.init?.body)).routes[0].request_mapping;
};

async function open() {
  const calls = backend();
  renderApp(<MapperPage />, "/lacznik/crm/polaczenie/ex1/mapowanie/zadanie", "/lacznik/:slug/polaczenie/:opId/mapowanie/:side");
  await screen.findByRole("button", { name: "Pole źródła request.body.FirstName" });
  return calls;
}

describe("MapperPage", () => {
  it("tworzy regułę klik-klik i pokazuje ostrzeżenie o wymaganym polu", async () => {
    const calls = await open();
    expect(await screen.findByText("Wymagane pole „pesel” nie ma reguły.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Pole źródła request.body.FirstName" }));
    await userEvent.click(screen.getByRole("button", { name: "Pole celu first_name" }));
    await waitFor(() => expect(lastRules(calls)).toEqual([{ target: "first_name", source: "request.body.FirstName" }]));
    expect(screen.getByText("first_name ← request.body.FirstName")).toBeInTheDocument();
  });

  it("tworzy regułę przeciągnięciem pola źródła na pole celu", async () => {
    const calls = await open();
    fireEvent.dragStart(screen.getByRole("button", { name: "Pole źródła request.body.LastName" }));
    fireEvent.drop(screen.getByRole("button", { name: "Pole celu last_name" }));
    await waitFor(() => expect(lastRules(calls)).toEqual([{ target: "last_name", source: "request.body.LastName" }]));
  });

  it("tablica na tablicę tworzy foreach i otwiera mapowanie elementów", async () => {
    const calls = await open();
    fireEvent.dragStart(screen.getByRole("button", { name: "Pole źródła request.body.Items" }));
    fireEvent.drop(screen.getByRole("button", { name: "Pole celu lines" }));
    await waitFor(() => expect(lastRules(calls)).toEqual([{ foreach: { source: "request.body.Items", target: "lines", rules: [] } }]));
    expect(await screen.findByRole("heading", { name: /Pętla lines/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Pole źródła item.Sku" }));
    await userEvent.click(screen.getByRole("button", { name: "Pole celu sku" }));
    await waitFor(() =>
      expect(lastRules(calls)).toEqual([{ foreach: { source: "request.body.Items", target: "lines", rules: [{ target: "sku", source: "item.Sku" }] } }]),
    );
  });

  it("dodaje transformację do reguły", async () => {
    const calls = await open();
    await userEvent.click(screen.getByRole("button", { name: "Pole źródła request.body.FirstName" }));
    await userEvent.click(screen.getByRole("button", { name: "Pole celu first_name" }));
    await userEvent.click(await screen.findByText("first_name ← request.body.FirstName"));
    const panel = screen.getByRole("region", { name: "Reguła" });
    await userEvent.click(within(panel).getByRole("radio", { name: "upper" }));
    await userEvent.click(within(panel).getByRole("button", { name: "Dodaj transformację" }));
    await waitFor(() =>
      expect(lastRules(calls)).toEqual([{ target: "first_name", source: "request.body.FirstName", transform: [{ name: "upper", args: {} }] }]),
    );
  });

  it("mapuje automatycznie pola o tej samej nazwie", async () => {
    const calls = await open();
    await userEvent.click(screen.getByRole("button", { name: "Mapuj automatycznie" }));
    await waitFor(() =>
      expect(lastRules(calls)).toEqual([
        { target: "first_name", source: "request.body.FirstName" },
        { target: "last_name", source: "request.body.LastName" },
      ]),
    );
  });
});
