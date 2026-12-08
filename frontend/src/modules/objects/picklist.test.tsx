import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ObjectDetailPage } from ".";
import { mockFetch, renderApp } from "../../test/utils";

const DEF = { id: "o1", key: "zgl", name: "Zgłoszenie", description: "", folder: "", systems: [], fields: [] };

describe("picklista", () => {
  it("dodaje klucze pojedynczo (Enter i przycisk), usuwa i zapisuje jako otwartą", async () => {
    const calls = mockFetch((url, init) => {
      if (url === "/api/objects/o1" && init?.method === "PUT") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        return { status: 200, body: { ...DEF, ...body } };
      }
      if (url === "/api/objects/zgl") return { status: 200, body: DEF };
      return { status: 200, body: [] };
    });
    renderApp(<ObjectDetailPage />, "/obiekty/zgl", "/obiekty/:key");
    await userEvent.click(await screen.findByRole("button", { name: "Dodaj pole" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Etykieta pola" }), "status");
    await userEvent.click(within(dialog).getByRole("radio", { name: "picklista" }));
    const input = within(dialog).getByRole("textbox", { name: "Nowy klucz" });
    await userEvent.type(input, "NOWE{Enter}");
    await userEvent.type(input, "ZAMK");
    await userEvent.click(within(dialog).getByRole("button", { name: "Dodaj klucz" }));
    await userEvent.type(input, "X{Enter}");
    await userEvent.click(within(dialog).getByRole("button", { name: "Usuń klucz: X" }));
    // Enter w polu klucza nie zamyka okna
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("switch", { name: "Lista zamknięta (restricted)" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.init?.method === "PUT")).toBe(true));
    const put = calls.find((c) => c.init?.method === "PUT")!;
    const sent = JSON.parse(String(put.init?.body)) as { fields: Record<string, unknown>[] };
    expect(sent.fields[0]).toMatchObject({ type: "choice", options: ["NOWE", "ZAMK"], restricted: false });
  });
});
