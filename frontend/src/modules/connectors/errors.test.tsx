import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { RoutePage } from ".";
import { renderApp } from "../../test/utils";
import { backend, patches } from "./fixtures.test-data";

describe("połączenie operacji", () => {
  const open = () => renderApp(<RoutePage />, "/lacznik/crm/polaczenie/ex1", "/lacznik/:slug/polaczenie/:opId");

  it("mapuje błąd systemu docelowego na błąd B klik-klik", async () => {
    const calls = backend();
    open();
    await waitFor(() => expect(screen.getByRole("heading", { name: "Utworzenie klienta → POST /customers" })).toBeInTheDocument());
    expect(screen.getByText(/1 reguł/)).toBeInTheDocument();
    const sources = screen.getByRole("list", { name: "Błędy systemu docelowego" });
    expect(within(sources).getByText("Przekroczony czas")).toBeInTheDocument();
    await userEvent.click(within(sources).getByRole("button", { name: "Połącz Not found" }));
    await userEvent.click(screen.getByRole("button", { name: "Połącz z Nie ma klienta" }));
    await waitFor(() =>
      expect(patches(calls).at(-1)?.routes).toEqual([expect.objectContaining({ errors: [{ source: "c404", target: "b404", mapping: [] }] })]),
    );
    const links = await screen.findByRole("list", { name: "Mapowania błędów" });
    expect(within(links).getByText(/Not found → Nie ma klienta/)).toBeInTheDocument();
    expect(within(links).getByRole("link", { name: "Mapowanie pól" })).toHaveAttribute("href", "/lacznik/crm/polaczenie/ex1/mapowanie/blad/0");
  });

  it("tester operacji pokazuje kroki, przebiegi tylko tej operacji", async () => {
    const calls = backend();
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Wyślij" }));
    expect((await screen.findAllByText("HTTP 201")).length).toBeGreaterThan(0);
    const steps = screen.getAllByRole("list", { name: "Kroki przebiegu" });
    expect(within(steps[0]!).getByText("odpowiedź dla A")).toBeInTheDocument();
    const test = calls.find((c) => c.url === "/api/connectors/crm/test/ex1");
    expect(JSON.parse(String(test?.init?.body)).body).toEqual({ FirstName: "Jan" });
    expect(calls.some((c) => c.url.includes("/runs?") && c.url.includes("operation=ex1"))).toBe(true);
  });
});
