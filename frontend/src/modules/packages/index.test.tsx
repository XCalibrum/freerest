import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { PackagesListPage, packageChannels, suggestChannel } from ".";
import { mockFetch, renderApp } from "../../test/utils";

describe("PackagesListPage", () => {
  it("wyświetla paczki startowe z API", async () => {
    mockFetch(() => ({
      status: 200,
      body: [
        {
          slug: "klienty",
          name: "Klienci",
          description: "Rejestr klientów: utworzenie, podgląd, lista i blokada.",
        },
        {
          slug: "aml",
          name: "AML",
          description: "Sprawdzenie transakcji AML.",
          installed: true,
          installed_at: "2026-11-27T10:00:00",
        },
      ],
    }));
    renderApp(<PackagesListPage />, "/paczki");
    await waitFor(() => expect(screen.getByText("Klienci")).toBeInTheDocument());
    expect(screen.getByText("Rejestr klientów: utworzenie, podgląd, lista i blokada.")).toBeInTheDocument();
    expect(screen.getByText("niezainstalowana")).toBeInTheDocument();
    expect(screen.getByText("zainstalowana")).toBeInTheDocument();
  });

  it("filtruje paczki po wpisanym tekście", async () => {
    mockFetch(() => ({
      status: 200,
      body: [
        { slug: "klienty", name: "Klienci", description: "Rejestr klientów" },
        { slug: "aml", name: "AML", description: "Sprawdzenie transakcji" },
      ],
    }));
    renderApp(<PackagesListPage />, "/paczki");
    await waitFor(() => expect(screen.getByText("Klienci")).toBeInTheDocument());
    await userEvent.type(screen.getByRole("textbox", { name: "Szukaj paczki" }), "transakc");
    expect(screen.queryByText("Klienci")).not.toBeInTheDocument();
    expect(screen.getByText("AML")).toBeInTheDocument();
  });

  it("instaluje paczkę pod nowym kluczem, gdy go wpisano", async () => {
    const calls = mockFetch((url) =>
      url === "/api/packages/import"
        ? { status: 200, body: { slug: "sklep-kopia", installed: true } }
        : { status: 200, body: [] },
    );
    renderApp(<PackagesListPage />, "/paczki");
    await userEvent.click(screen.getByRole("button", { name: "Wczytaj paczkę" }));
    const pkg = { system: { slug: "sklep", name: "Sklep" }, services: [], endpoints: [] };
    await userEvent.click(screen.getByRole("textbox", { name: "Zawartość paczki" }));
    await userEvent.paste(JSON.stringify(pkg));
    await userEvent.type(screen.getByRole("textbox", { name: "Klucz systemu (opcjonalnie)" }), "sklep-kopia");
    await userEvent.click(screen.getAllByRole("button", { name: "Wczytaj paczkę" }).at(-1)!);
    await waitFor(() => expect(calls.some((c) => c.url === "/api/packages/import")).toBe(true));
    const sent = JSON.parse(String(calls.find((c) => c.url === "/api/packages/import")!.init!.body));
    expect(sent.system).toEqual({ slug: "sklep-kopia", name: "Sklep" });
  });
  it("kopia pod nowym kluczem dostaje nowe nazwy kanałów (propozycja do poprawienia)", async () => {
    const calls = mockFetch((url) =>
      url === "/api/packages/import"
        ? { status: 200, body: { slug: "sklep-kopia", installed: true } }
        : { status: 200, body: [] },
    );
    renderApp(<PackagesListPage />, "/paczki");
    await userEvent.click(screen.getByRole("button", { name: "Wczytaj paczkę" }));
    const pkg = {
      system: { slug: "sklep", name: "Sklep" },
      topics: [{ slug: "wplaty" }],
      queues: [{ slug: "rozliczenia" }, { slug: "rozliczenia.dlq", dead_letter_of: "rozliczenia" }],
      exchanges: [{ name: "rozliczenia.dlx" }],
    };
    await userEvent.click(screen.getByRole("textbox", { name: "Zawartość paczki" }));
    await userEvent.paste(JSON.stringify(pkg));
    expect(screen.queryByText("Nowe nazwy kanałów")).not.toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: "Klucz systemu (opcjonalnie)" }), "sklep-kopia");
    expect(screen.getByRole("textbox", { name: "wplaty" })).toHaveValue("sklep-kopia.wplaty");
    expect(screen.queryByRole("textbox", { name: "rozliczenia.dlq" })).not.toBeInTheDocument();
    const queue = screen.getByRole("textbox", { name: "rozliczenia" });
    await userEvent.clear(queue);
    await userEvent.type(queue, "rozliczenia-kopia");
    await userEvent.click(screen.getAllByRole("button", { name: "Wczytaj paczkę" }).at(-1)!);
    await waitFor(() => expect(calls.some((c) => c.url === "/api/packages/import")).toBe(true));
    const sent = JSON.parse(String(calls.find((c) => c.url === "/api/packages/import")!.init!.body));
    expect(sent.rename_channels).toEqual({ wplaty: "sklep-kopia.wplaty", rozliczenia: "rozliczenia-kopia" });
  });

  it("ostrzega, że instalacja pod istniejącym kluczem zastąpi system", async () => {
    mockFetch((url) =>
      url === "/api/systems" ? { status: 200, body: [{ slug: "sklep" }] } : { status: 200, body: [] },
    );
    renderApp(<PackagesListPage />, "/paczki");
    await userEvent.click(screen.getByRole("button", { name: "Wczytaj paczkę" }));
    await userEvent.click(screen.getByRole("textbox", { name: "Zawartość paczki" }));
    await userEvent.paste(JSON.stringify({ system: { slug: "sklep" } }));
    expect(await screen.findByRole("status")).toHaveTextContent("System „sklep” już istnieje.");
    await userEvent.type(screen.getByRole("textbox", { name: "Klucz systemu (opcjonalnie)" }), "sklep-kopia");
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});

describe("packageChannels / suggestChannel", () => {
  it("pomija DLQ, DLX i tematy pochodne, zostawia własne exchange", () => {
    const pkg = {
      topics: ["a", { slug: "a.DLT", dead_letter_of: "a" }],
      queues: [{ slug: "q" }, { slug: "q.dlq", dead_letter_of: "q" }],
      exchanges: [{ name: "q.dlx" }, { name: "wysylka" }],
    };
    expect(packageChannels(pkg)).toEqual(["a", "q", "wysylka"]);
    expect(packageChannels(null)).toEqual([]);
  });

  it("zamienia stary klucz systemu w nazwie, inaczej dodaje prefiks", () => {
    expect(suggestChannel("zamowienie-sklep-queue", "sklep", "sklep-kopia")).toBe("zamowienie-sklep-kopia-queue");
    expect(suggestChannel("wplaty", "sklep", "kopia")).toBe("kopia.wplaty");
  });
});
