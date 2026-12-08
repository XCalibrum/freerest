import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueueDetailPage } from ".";
import { mockFetch, renderApp } from "../../test/utils";

const QUEUE = {
  id: "q1",
  slug: "platnosci",
  name: "Płatności",
  description: "",
  system: "bank",
  channel: "rabbit",
  exchange: "",
  routing_key: "platnosci",
  durable: true,
  queue_type: "quorum",
  exclusive: false,
  auto_delete: false,
  arguments: { "x-delivery-limit": 3 },
  config: { state: "ok", reject: { percent: 0, when: null } },
  dead_letter_of: "",
};
const SYSTEM = { id: "s1", slug: "bank", name: "Bank", description: "", folder: "" };

describe("QueueDetailPage — broker W7", () => {
  it("tworzy DLQ, dodaje binding z nowym exchange, wysyła z właściwościami i wstrzymuje kolejkę", async () => {
    const calls = mockFetch((url, init) => {
      if (url === "/api/systems/bank") return { status: 200, body: SYSTEM };
      if (url.startsWith("/api/queues?system=")) return { status: 200, body: [QUEUE] };
      if (url === "/api/exchanges" && !init?.method) return { status: 200, body: [] };
      if (url.endsWith("/stats"))
        return {
          status: 200,
          body: {
            ready: 2,
            unacked: 1,
            held: 0,
            dead: 0,
            consumers: [
              { tag: "w1", client: "app", prefetch: 5, delivered: 3, unacked: 1, last_seen: "t" },
            ],
          },
        };
      if (init?.method === "PUT")
        return { status: 200, body: { ...QUEUE, config: { ...QUEUE.config, state: "paused" } } };
      if (init?.method === "POST") return { status: 200, body: {} };
      return { status: 200, body: [] };
    });
    renderApp(
      <QueueDetailPage />,
      "/systemy/bank/kolejki/platnosci",
      "/systemy/:sysSlug/kolejki/:queueSlug",
    );
    const user = userEvent.setup();
    expect(await screen.findByText("w1 (app)")).toBeInTheDocument();
    expect(screen.getByText("gotowe: 2")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Utwórz DLQ" }));
    await waitFor(() =>
      expect(calls.some((c) => c.url === "/api/queues/platnosci/dlq")).toBe(true),
    );

    await user.type(screen.getByRole("textbox", { name: "Exchange" }), "zdarzenia");
    await user.type(screen.getByRole("textbox", { name: "Klucz routingu" }), "*.pl");
    await user.click(screen.getByRole("radio", { name: "topic" }));
    await user.click(screen.getByRole("button", { name: "Dodaj binding" }));
    await waitFor(() =>
      expect(calls.some((c) => c.url === "/api/exchanges/zdarzenia/bindings")).toBe(true),
    );
    const created = calls.find((c) => c.url === "/api/exchanges" && c.init?.method === "POST");
    expect(JSON.parse(String(created?.init?.body))).toMatchObject({
      name: "zdarzenia",
      type: "topic",
    });

    await user.type(screen.getByRole("textbox", { name: "correlation-id" }), "c-1");
    await user.click(screen.getByRole("button", { name: "Wyślij" }));
    const isSend = (c: { url: string; init?: RequestInit }) =>
      c.url === "/api/queues/platnosci/messages" && c.init?.method === "POST";
    await waitFor(() => expect(calls.some(isSend)).toBe(true));
    const sent = calls.find(isSend);
    expect(JSON.parse(String(sent?.init?.body)).properties).toEqual({ correlation_id: "c-1" });

    await user.click(screen.getByRole("radio", { name: "wstrzymany" }));
    await waitFor(() =>
      expect(calls.some((c) => c.url === "/api/queues/platnosci/config")).toBe(true),
    );
    const put = calls.find((c) => c.url === "/api/queues/platnosci/config");
    expect(JSON.parse(String(put?.init?.body))).toEqual({ state: "paused" });
  });
});
