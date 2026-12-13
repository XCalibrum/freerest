/** shell: shell aplikacji (szyna, szuflada, motyw, tryb zaawansowany). */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AdvancedOnly, AppShell, SettingsPage } from ".";
import { mockFetch, renderApp } from "../../test/utils";

/** jsdom nie ma `matchMedia`: podmieniamy ją tak, aby test zdecydował, czy ekran jest szeroki. */
function setWide(wide: boolean) {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: wide,
    media: query,
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }));
}

beforeEach(() => localStorage.clear());
afterEach(() => {
  vi.unstubAllGlobals();
  document.documentElement.classList.remove("dark");
});

describe("AppShell", () => {
  it("zwija szynę do ikon i zapamiętuje wybór", async () => {
    setWide(true);
    renderApp(<AppShell>treść</AppShell>, "/systemy");
    expect(screen.getByRole("link", { name: "Systemy" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Zwiń menu" }));
    expect(localStorage.getItem("freerest.rail.collapsed")).toBe("1");
    expect(screen.getByRole("button", { name: "Rozwiń menu" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
  });

  it("przełącza ciemny motyw z ekranu ustawień", async () => {
    setWide(true);
    renderApp(
      <AppShell>
        <SettingsPage />
      </AppShell>,
      "/ustawienia",
    );
    await userEvent.click(screen.getByRole("switch", { name: "Ciemny motyw" }));
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(localStorage.getItem("freerest.dark")).toBe("1");
  });

  it("menu Paczki jest domyślnie ukryte i wraca po włączeniu w ustawieniach", async () => {
    setWide(true);
    renderApp(
      <AppShell>
        <SettingsPage />
      </AppShell>,
      "/ustawienia",
    );
    expect(screen.queryByRole("link", { name: "Paczki" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("switch", { name: "Menu Paczki" }));
    expect(screen.getByRole("link", { name: "Paczki" })).toBeInTheDocument();
    expect(localStorage.getItem("freerest.nav.packages")).toBe("1");
  });

  it("menu Łącznik jest domyślnie ukryte i wraca po włączeniu w ustawieniach", async () => {
    setWide(true);
    renderApp(
      <AppShell>
        <SettingsPage />
      </AppShell>,
      "/ustawienia",
    );
    // sekcja Integrator znika razem z jedyną opcjonalną pozycją
    expect(screen.queryByRole("link", { name: "Łącznik" })).not.toBeInTheDocument();
    expect(screen.queryByText("Integrator")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("switch", { name: "Menu Łącznik" }));
    expect(screen.getByRole("link", { name: "Łącznik" })).toBeInTheDocument();
    expect(screen.getByText("Integrator")).toBeInTheDocument();
    expect(localStorage.getItem("freerest.nav.connector")).toBe("1");
  });

  it("elementy zaawansowane pojawiają się dopiero po włączeniu trybu", async () => {
    setWide(true);
    renderApp(
      <AppShell>
        <SettingsPage />
        <AdvancedOnly>tajne pole</AdvancedOnly>
      </AppShell>,
      "/ustawienia",
    );
    expect(screen.queryByText("tajne pole")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("switch", { name: "Widok zaawansowany" }));
    expect(screen.getByText("tajne pole")).toBeInTheDocument();
  });

  it("menu jest podzielone na sekcje: Usługi, Brokerzy, Integrator, System", async () => {
    setWide(true);
    renderApp(
      <AppShell>
        <SettingsPage />
      </AppShell>,
      "/ustawienia",
    );
    // opcjonalne menu włączamy w Ustawieniach, pozostałe sekcje są zawsze widoczne
    await userEvent.click(screen.getByRole("switch", { name: "Menu Paczki" }));
    await userEvent.click(screen.getByRole("switch", { name: "Menu Łącznik" }));
    for (const title of ["System", "Usługi", "Tematy i kolejki", "Integrator"])
      expect(screen.getByText(title)).toBeInTheDocument();
    // pozycje w odpowiednich sekcjach
    expect(screen.getByRole("link", { name: "Systemy" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Paczki" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Kolejki" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ustawienia" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Łącznik" })).toBeInTheDocument();
  });

  it("na wąskim ekranie menu jest szufladą, Escape ją zamyka", async () => {
    setWide(false);
    renderApp(<AppShell>treść</AppShell>, "/");
    const burger = screen.getByRole("button", { name: "Otwórz menu" });
    expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
    await userEvent.click(burger);
    const nav = screen.getByRole("navigation", { name: "Menu" });
    // pierwszą pozycją nowej kolejności menu są Systemy
    const first = screen.getByRole("link", { name: "Systemy" });
    expect(nav).toBeInTheDocument();
    expect(document.activeElement).toBe(first);
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
    expect(document.activeElement).toBe(burger);
  });

  it("pole hosta publicznego ładuje wartość z backendu i zapisuje po wyjściu z pola", async () => {
    setWide(true);
    const calls = mockFetch((_url, init) =>
      init?.method === "PUT"
        ? { status: 200, body: { public_host: "freerest.lan", effective_host: "freerest.lan" } }
        : { status: 200, body: { public_host: "stary.lan", effective_host: "stary.lan" } },
    );
    renderApp(
      <AppShell>
        <SettingsPage />
      </AppShell>,
      "/ustawienia",
    );
    const field = await screen.findByRole("textbox", { name: /Host publiczny/ });
    expect(field).toHaveValue("stary.lan");
    await userEvent.clear(field);
    await userEvent.type(field, "freerest.lan");
    await userEvent.tab();
    const put = calls.find((c) => c.init?.method === "PUT");
    expect(put).toBeDefined();
    expect(JSON.parse(String(put?.init?.body))).toEqual({ public_host: "freerest.lan" });
    expect(await screen.findByDisplayValue("freerest.lan")).toBeInTheDocument();
  });

  it("komunikat błędu zapisu hosta publicznego jest widoczny pod polem", async () => {
    setWide(true);
    mockFetch((_url, init) =>
      init?.method === "PUT"
        ? {
            status: 400,
            body: {
              error: {
                code: "app.validation",
                message: "Dane nie przeszły walidacji.",
                issues: ["public_host: podaj samą nazwę hosta"],
              },
            },
          }
        : { status: 200, body: { public_host: "", effective_host: "" } },
    );
    renderApp(
      <AppShell>
        <SettingsPage />
      </AppShell>,
      "/ustawienia",
    );
    const field = await screen.findByRole("textbox", { name: /Host publiczny/ });
    await userEvent.clear(field);
    await userEvent.type(field, "http://freerest.lan:8300");
    await userEvent.tab();
    expect(await screen.findByText(/public_host: podaj samą nazwę hosta/)).toBeInTheDocument();
  });

  it("pokazuje wersję w menu i historię zmian w karcie O programie", async () => {
    setWide(true);
    mockFetch((url) =>
      url === "/api/about"
        ? {
            status: 200,
            body: {
              version: "0.0.1",
              history: [{ version: "0.0.1", date: "2026-12-13", pl: "Początek numeracji", en: "Start" }],
              provider: "Calibrum",
              license: "Apache-2.0",
              repository: "https://github.com/XCalibrum/freerest",
            },
          }
        : { status: 200, body: {} },
    );
    renderApp(
      <AppShell>
        <SettingsPage />
      </AppShell>,
      "/ustawienia",
    );
    expect(await screen.findByRole("link", { name: "v0.0.1" })).toHaveAttribute("href", "/ustawienia");
    expect(await screen.findByRole("heading", { name: "O programie" })).toBeInTheDocument();
    expect(screen.getByText(/Początek numeracji/)).toBeInTheDocument();
  });
});
