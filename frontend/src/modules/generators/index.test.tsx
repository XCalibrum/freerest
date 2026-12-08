import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { GeneratorCard } from ".";
import { mockFetch, renderApp } from "../../test/utils";

describe("GeneratorCard", () => {
  it("uruchamia burst z rekordów obiektu i pozwala zatrzymać przebieg", async () => {
    let started: Record<string, unknown> | null = null;
    let stopped = false;
    const calls = mockFetch((url, init) => {
      if (url === "/api/generators" && init?.method === "POST") {
        started = JSON.parse(String(init.body));
        return { status: 200, body: {} };
      }
      if (url.endsWith("/stop")) {
        stopped = true;
        return { status: 200, body: {} };
      }
      if (url.startsWith("/api/generators?target="))
        return {
          status: 200,
          body: started
            ? [
                {
                  id: "r1",
                  scenario: "burst",
                  status: stopped ? "stopped" : "running",
                  sent: 3,
                  total: 20,
                  progress: 0.15,
                  error: "",
                  started_at: "2026-11-28T10:00:00",
                },
              ]
            : [],
        };
      return { status: 404, body: {} };
    });
    renderApp(<GeneratorCard targetKind="queue" target="wysylki" />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("radio", { name: "burst" }));
    await user.click(screen.getByRole("radio", { name: "rekordy" }));
    await user.clear(
      screen.getByRole("textbox", {
        name: "Liczba komunikatów (0 = bez końca)",
      }),
    );
    await user.type(
      screen.getByRole("textbox", {
        name: "Liczba komunikatów (0 = bez końca)",
      }),
      "20",
    );
    await user.type(
      screen.getByRole("textbox", { name: "Klucz obiektu" }),
      "towar",
    );
    await user.click(screen.getByRole("button", { name: "Uruchom" }));
    await waitFor(() => expect(started).not.toBeNull());
    expect(started).toMatchObject({
      target_kind: "queue",
      target: "wysylki",
      scenario: "burst",
      source: "records",
      object: "towar",
      count: 20,
    });
    expect(await screen.findByText(/3 \/ 20/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Zatrzymaj" }));
    await waitFor(() => expect(stopped).toBe(true));
    expect(calls.some((c) => c.url === "/api/generators/r1/stop")).toBe(true);
  });

  it("dla kanału obiektu wybiera rekordy w oknie i wysyła ich id", async () => {
    let started: Record<string, unknown> | null = null;
    mockFetch((url, init) => {
      if (url === "/api/generators" && init?.method === "POST") {
        started = JSON.parse(String(init.body));
        return { status: 200, body: {} };
      }
      if (url.startsWith("/api/generators?target=")) return { status: 200, body: [] };
      if (url === "/api/objects/towar")
        return {
          status: 200,
          body: {
            id: "o1",
            key: "towar",
            name: "Towar",
            fields: [{ key: "n", label: "Nazwa", type: "text" }],
            publish_expand: ["kategoria"],
          },
        };
      if (url.startsWith("/api/objects/towar/records"))
        return {
          status: 200,
          body: [
            { id: "a", data: { n: "Alfa", meta: { kolor: "red" } } },
            { id: "b", data: { n: "Beta" } },
          ],
        };
      return { status: 404, body: {} };
    });
    renderApp(<GeneratorCard targetKind="topic" target="towar-zdarzenia" object="towar" />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("radio", { name: "rekordy" }));
    expect(screen.queryByRole("textbox", { name: "Klucz obiektu" })).toBeNull();
    const pick = await screen.findByRole("button", { name: "Wybierz rekordy" });
    await waitFor(() => expect(pick).toBeEnabled());
    await user.click(pick);
    await user.click(await screen.findByRole("checkbox", { name: "Nazwa: Beta" }));
    await user.click(screen.getByRole("checkbox", { name: "Nazwa: Alfa" }));
    expect(screen.getByText(/"kolor": "red"/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Użyj wybranych" }));
    expect(screen.getByText("Wybrane rekordy: 2")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Uruchom" }));
    await waitFor(() => expect(started).not.toBeNull());
    expect(started).toMatchObject({
      source: "records",
      object: "towar",
      record_ids: ["b", "a"],
      expand: ["kategoria"],
      template: { event: "towar.created", object: "towar", record: "{{record}}" },
    });
  });
});
