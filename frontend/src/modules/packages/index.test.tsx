import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { PackagesListPage } from ".";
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
});
