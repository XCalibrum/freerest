import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { EventDetailPage } from ".";
import { mockFetch, renderApp } from "../../test/utils";

const CONFIG = {
  partitions: 3,
  replication_factor: 1,
  retention_ms: 604800000,
  retention_bytes: -1,
  cleanup_policy: "delete",
  max_message_bytes: 1048588,
  schema: null,
  dead_letter: true,
  retries: 0,
  retry_delay_ms: 0,
  state: "ok",
  reject: { percent: 0, when: null },
};
const SYSTEM = { id: "s1", slug: "bank", name: "Bank", description: "", folder: "" };
const topic = (slug: string, dlt = "") => ({
  id: slug,
  slug,
  name: slug,
  system: "bank",
  channel: "kafka",
  config: CONFIG,
  dead_letter_of: dlt,
  readonly: Boolean(dlt),
});
const ROUTE = "/systemy/:sysSlug/eventy/:topicSlug";

describe("EventDetailPage — Kafka W7", () => {
  it("publikuje z kluczem i nagłówkami, zmienia partycje i resetuje grupę", async () => {
    const calls = mockFetch((url, init) => {
      if (url === "/api/systems/bank") return { status: 200, body: SYSTEM };
      if (url.startsWith("/api/topics?system=")) return { status: 200, body: [topic("platnosci")] };
      if (url.endsWith("/groups"))
        return {
          status: 200,
          body: [
            {
              group: "ksiegowosc",
              clients: ["app-1"],
              last_seen: "t",
              lag: 4,
              partitions: [{ partition: 0, committed: 1, end: 5, lag: 4 }],
            },
          ],
        };
      if (init?.method === "PUT")
        return { status: 200, body: { ...topic("platnosci"), config: { ...CONFIG, partitions: 6 } } };
      if (init?.method === "POST") return { status: 200, body: {} };
      return { status: 200, body: [] };
    });
    renderApp(<EventDetailPage />, "/systemy/bank/eventy/platnosci", ROUTE);
    const user = userEvent.setup();
    expect(await screen.findByText(/ksiegowosc · lag/)).toBeInTheDocument();
    await user.type(screen.getByRole("textbox", { name: "Klucz (partycjonowanie)" }), "klient-7");
    await user.click(screen.getByRole("textbox", { name: "Nagłówki JSON" }));
    await user.paste('{"trace": "a"}');
    await user.click(screen.getByRole("button", { name: "Opublikuj" }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/publish"))).toBe(true));
    const pub = calls.find((c) => c.url.endsWith("/publish"));
    expect(JSON.parse(String(pub?.init?.body))).toMatchObject({
      key: "klient-7",
      headers: { trace: "a" },
    });

    const partitions = screen.getByRole("textbox", { name: "Partycje (tylko w górę)" });
    await user.clear(partitions);
    await user.type(partitions, "6{Enter}");
    await waitFor(() =>
      expect(calls.some((c) => c.url === "/api/topics/platnosci/config")).toBe(true),
    );
    const put = calls.find((c) => c.url === "/api/topics/platnosci/config");
    expect(JSON.parse(String(put?.init?.body))).toEqual({ partitions: 6 });

    await user.click(screen.getByRole("button", { name: "Od początku" }));
    await waitFor(() =>
      expect(
        calls.some((c) => c.url === "/api/topics/platnosci/groups/ksiegowosc/reset"),
      ).toBe(true),
    );
  });

  it("na temacie DLT pozwala ponowić rekordy na temat źródłowy", async () => {
    const calls = mockFetch((url, init) => {
      if (url === "/api/systems/bank") return { status: 200, body: SYSTEM };
      if (url.startsWith("/api/topics?system="))
        return { status: 200, body: [topic("platnosci.DLT", "platnosci")] };
      if (url.endsWith("/events/count")) return { status: 200, body: { total: 1 } };
      if (url.includes("/events?"))
        return {
          status: 200,
          body: [
            {
              id: "e1",
              topic: "platnosci.DLT",
              payload: { kwota: 500 },
              occurred_at: "t",
              source: "dead-letter:platnosci",
              key: "k",
              headers: { "kafka_dlt-exception-message": "symulowane odrzucenie" },
              partition: 0,
              offset: 0,
              status: "ok",
            },
          ],
        };
      if (init?.method === "POST") return { status: 200, body: { replayed: 1 } };
      return { status: 200, body: [] };
    });
    renderApp(<EventDetailPage />, "/systemy/bank/eventy/platnosci.DLT", ROUTE);
    const user = userEvent.setup();
    expect(await screen.findByText(/symulowane odrzucenie/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /DLT tematu platnosci/ })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Ponów" }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/replay"))).toBe(true));
    const replay = calls.find((c) => c.url.endsWith("/replay"));
    expect(JSON.parse(String(replay?.init?.body))).toEqual({ ids: ["e1"] });
  });
});
