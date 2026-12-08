import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueueDetailPage } from ".";
import { mockFetch, renderApp } from "../../test/utils";

const QUEUE = {
  id: "q1",
  slug: "klienty-komunikaty",
  name: "Komunikaty o klientach",
  description: "",
  system: "klienty",
  channel: "rabbit",
  exchange: "",
  routing_key: "klienty-komunikaty",
  durable: true,
};
const SYSTEM = { id: "s1", slug: "klienty", name: "Klienci", description: "", folder: "" };

describe("QueueDetailPage pod systemem", () => {
  it("pokazuje kolejkę w ścieżce systemu i wysyła komunikat z formularza", async () => {
    let sent: Record<string, unknown> | null = null;
    const calls = mockFetch((url, init) => {
      if (url === "/api/systems/klienty") return { status: 200, body: SYSTEM };
      if (url.startsWith("/api/queues?system=")) return { status: 200, body: [QUEUE] };
      if (url.endsWith("/messages") && init?.method === "POST") {
        sent = JSON.parse(String(init.body)).payload;
        return { status: 200, body: {} };
      }
      if (url.endsWith("/messages/count")) return { status: 200, body: { total: 1 } };
      if (url.includes("/messages?"))
        return {
          status: 200,
          body: sent
            ? [
                {
                  id: "m1",
                  queue: "klienty-komunikaty",
                  payload: sent,
                  delivered_at: "2026-11-28T07:00:00",
                  source: "ui",
                },
              ]
            : [],
        };
      return { status: 404, body: { error: { code: "test.unhandled", message: url } } };
    });
    renderApp(
      <QueueDetailPage />,
      "/systemy/klienty/kolejki/klienty-komunikaty",
      "/systemy/:sysSlug/kolejki/:queueSlug",
    );
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "Komunikaty o klientach" })).toBeInTheDocument(),
    );
    // ścieżka prowadzi do systemu, nie do oddzielnej zakładki „Kolejki”
    expect(screen.getByRole("link", { name: "Klienci" })).toHaveAttribute("href", "/systemy/klienty");
    expect(screen.queryByRole("link", { name: "Kolejki" })).not.toBeInTheDocument();
    const area = screen.getByRole("textbox", { name: "Wiadomość JSON" });
    await userEvent.clear(area);
    await userEvent.paste('{ "typ": "wydano" }');
    await userEvent.click(screen.getByRole("button", { name: "Wyślij" }));
    await waitFor(() => expect(screen.getByText(/"typ":"wydano"/)).toBeInTheDocument());
    expect(
      calls.some((c) => c.url.endsWith("/api/queues/klienty-komunikaty/messages")),
    ).toBe(true);
    // kanały żyją w systemie — bez folderów
    expect(calls.some((c) => c.url.startsWith("/api/folders"))).toBe(false);
  });

  it("karta Bindingi ma iconkę (i) z wyjaśnieniem parametrów", async () => {
    mockFetch((url) => {
      if (url === "/api/systems/klienty") return { status: 200, body: SYSTEM };
      if (url.startsWith("/api/queues?system=")) return { status: 200, body: [QUEUE] };
      return { status: 200, body: [] };
    });
    renderApp(
      <QueueDetailPage />,
      "/systemy/klienty/kolejki/klienty-komunikaty",
      "/systemy/:sysSlug/kolejki/:queueSlug",
    );
    const heading = await screen.findByRole("heading", { name: "Bindingi" });
    const card = heading.closest("section") as HTMLElement;
    const icon = within(card).getByRole("button", { name: "Wyjaśnienie parametrów" });
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    await userEvent.hover(icon);
    const tip = await screen.findByRole("tooltip");
    expect(tip).toHaveTextContent("Klucz routingu");
    expect(tip).toHaveTextContent("topic: to wzorzec");
    await userEvent.unhover(icon);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });
});