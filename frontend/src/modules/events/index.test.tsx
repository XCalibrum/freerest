import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { EventDetailPage } from ".";
import { mockFetch, renderApp } from "../../test/utils";

const TOPIC = {
  id: "t1",
  slug: "aml-decyzje",
  name: "Decyzje AML",
  system: "aml",
  channel: "kafka",
};
const SYSTEM = { id: "s1", slug: "aml", name: "AML", description: "", folder: "" };

describe("EventDetailPage pod systemem", () => {
  it("pokazuje temat w ścieżce systemu i publikuje payload z formularza", async () => {
    let published: Record<string, unknown> | null = null;
    const calls = mockFetch((url, init) => {
      if (url === "/api/systems/aml") return { status: 200, body: SYSTEM };
      if (url.startsWith("/api/topics?system=")) return { status: 200, body: [TOPIC] };
      if (url.endsWith("/publish") && init?.method === "POST") {
        published = JSON.parse(String(init.body)).payload;
        return { status: 200, body: {} };
      }
      if (url.endsWith("/events/count")) return { status: 200, body: { total: 1 } };
      if (url.includes("/events?"))
        return {
          status: 200,
          body: published
            ? [
                {
                  id: "e1",
                  topic: "aml-decyzje",
                  payload: published,
                  occurred_at: "2026-11-28T07:00:00",
                  source: "ui",
                },
              ]
            : [],
        };
      return { status: 404, body: { error: { code: "test.unhandled", message: url } } };
    });
    renderApp(
      <EventDetailPage />,
      "/systemy/aml/eventy/aml-decyzje",
      "/systemy/:sysSlug/eventy/:topicSlug",
    );
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "Decyzje AML" })).toBeInTheDocument(),
    );
    // ścieżka prowadzi do systemu, nie do oddzielnej zakładki „Eventy”
    expect(screen.getByRole("link", { name: "AML" })).toHaveAttribute("href", "/systemy/aml");
    expect(screen.queryByRole("link", { name: "Eventy" })).not.toBeInTheDocument();
    const area = screen.getByRole("textbox", { name: "Payload JSON" });
    await userEvent.clear(area);
    await userEvent.paste('{ "decyzja": "accept" }');
    await userEvent.click(screen.getByRole("button", { name: "Opublikuj" }));
    await waitFor(() => expect(screen.getByText(/"decyzja":"accept"/)).toBeInTheDocument());
    expect(calls.some((c) => c.url.endsWith("/api/topics/aml-decyzje/publish"))).toBe(true);
    // kanały żyją w systemie — bez folderów
    expect(calls.some((c) => c.url.startsWith("/api/folders"))).toBe(false);
  });

  it("nie pokazuje plakietki kanału i usuwa temat przyciskiem „Usuń temat”", async () => {
    const calls = mockFetch((url, init) => {
      if (url === "/api/systems/aml") return { status: 200, body: SYSTEM };
      if (url.startsWith("/api/topics?system=")) return { status: 200, body: [TOPIC] };
      if (url === "/api/topics/aml-decyzje" && init?.method === "DELETE")
        return { status: 200, body: { ok: true } };
      return { status: 200, body: [] };
    });
    renderApp(
      <EventDetailPage />,
      "/systemy/aml/eventy/aml-decyzje",
      "/systemy/:sysSlug/eventy/:topicSlug",
    );
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "Decyzje AML" })).toBeInTheDocument(),
    );
    // kanał „kafka” nie jest potrzebny na ekranie tematu
    expect(screen.queryByText("kafka")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Usuń temat" }));
    await waitFor(() =>
      expect(calls.some((c) => c.url === "/api/topics/aml-decyzje" && c.init?.method === "DELETE"))
        .toBe(true),
    );
  });
});