import { beforeEach, describe, expect, it } from "vitest";
import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AgentPage, AgentSettingsCard } from "./index";
import type { Conversation, Message } from "./data";
import { mockFetch, renderApp } from "../../test/utils";

/** Atrapa EventSource: test sam wysyła nazwane zdarzenia. */
class FakeSource {
  static last: FakeSource | null = null;
  closed = false;
  handlers: Record<string, (e: { data: string }) => void> = {};
  constructor(readonly url: string) {
    FakeSource.last = this;
  }
  addEventListener(kind: string, fn: (e: { data: string }) => void) {
    this.handlers[kind] = fn;
  }
  close() {
    this.closed = true;
  }
  push(kind: string, data: unknown) {
    act(() => this.handlers[kind]?.({ data: JSON.stringify(data) }));
  }
}

const message = (over: Partial<Message>): Message => ({
  id: "m",
  role: "assistant",
  text: "",
  attachments: [],
  blocks: [],
  status: "done",
  error: "",
  ...over,
});
const question = message({ id: "q", role: "user", text: "Zrób CRM" });

function setup(route: string, engine = "claude-cli", first: Partial<Conversation> = {}) {
  const state: { talk: Conversation } = {
    talk: { id: "c1", title: "", updated_at: "", running: false, pending: [], messages: [], engine: "", model: "", effort: "", ...first },
  };
  const calls = mockFetch((url, init) => {
    const method = init?.method ?? "GET";
    if (url === "/api/agent/status")
      return { status: 200, body: { engine, ready: Boolean(engine), version: "1", problem: "" } };
    if (url === "/api/agent/models")
      return {
        status: 200,
        body: { engine, models: ["haiku", "opus"], efforts: ["low", "high"], model: "haiku", effort: "", problem: "" },
      };
    if (url === "/api/agent/conversations")
      return method === "POST"
        ? { status: 201, body: state.talk }
        : { status: 200, body: [{ id: "c1", title: "CRM", updated_at: "", running: false }] };
    if (url.includes("/attachments?name=")) {
      state.talk = { ...state.talk, pending: [{ name: "a.csv", size: 3 }] };
      return { status: 201, body: {} };
    }
    if (url.endsWith("/messages")) {
      state.talk = {
        ...state.talk,
        title: "Zrób CRM",
        running: true,
        pending: [],
        messages: [question, message({ id: "a", status: "running" })],
      };
      return { status: 202, body: state.talk };
    }
    if (url.endsWith("/stop"))
      state.talk = {
        ...state.talk,
        running: false,
        messages: [question, message({ id: "a", status: "cancelled" })],
      };
    return { status: 200, body: state.talk };
  });
  renderApp(<AgentPage />, route, "/agent/:id?");
  return { calls, state };
}

beforeEach(() => {
  vi.stubGlobal("EventSource", FakeSource);
  FakeSource.last = null;
});

describe("czat z agentem", () => {
  it("zakłada rozmowę, pokazuje odpowiedź na żywo i wynik", async () => {
    const { calls, state } = setup("/agent");
    await screen.findByText("CRM");
    await userEvent.type(screen.getByLabelText("Wiadomość"), "Zrób CRM{Enter}");
    await waitFor(() => expect(FakeSource.last).not.toBeNull());
    const sent = calls.find((c) => c.url.endsWith("/messages"));
    expect(sent?.init?.body).toBe(JSON.stringify({ text: "Zrób CRM", model: "", effort: "" }));
    expect(screen.getByLabelText("Wiadomość")).toHaveValue("");

    const source = FakeSource.last!;
    const tool = { type: "tool", id: "1", name: "create_system", input: { name: "CRM" }, ok: null, result: "" };
    source.push("snapshot", { blocks: [], partial: "Two" });
    source.push("thinking", {});
    expect(screen.getByText("Agent myśli")).toBeInTheDocument();
    source.push("delta", { text: "rzę" });
    expect(screen.getByText("Tworzę")).toBeInTheDocument();
    source.push("block", { index: 0, block: { type: "text", text: "Tworzę" } });
    source.push("block", { index: 1, block: tool });
    expect(screen.getAllByText("Tworzę")).toHaveLength(1);
    expect(screen.getByText("create_system")).toBeInTheDocument();
    expect(screen.getByText("Agent pracuje")).toBeInTheDocument();

    const blocks = [{ type: "text" as const, text: "Gotowe: [CRM](/systemy/crm)" }];
    state.talk = { ...state.talk, running: false, messages: [question, message({ id: "a", blocks })] };
    source.push("done", {});
    expect(await screen.findByRole("link", { name: "CRM", description: "" })).toBeTruthy();
    expect(source.closed).toBe(true);
    expect(screen.queryByText("Agent pracuje")).toBeNull();
  });

  it("wybiera model i poziom myślenia dla rozmowy", async () => {
    const { calls } = setup("/agent/c1", "claude-cli", { engine: "claude-cli", effort: "high" });
    const button = await screen.findByRole("button", { name: "Model i myślenie" });
    await waitFor(() => expect(button).toHaveTextContent("haiku· Głębokie"));
    await userEvent.click(button);
    await userEvent.click(screen.getByRole("combobox", { name: "Model" }));
    fireEvent.mouseDown(await screen.findByRole("option", { name: "opus" }));
    await userEvent.click(screen.getByRole("radio", { name: "Krótkie" }));
    expect(button).toHaveTextContent("opus· Krótkie");
    await userEvent.type(screen.getByLabelText("Wiadomość"), "Dalej{Enter}");
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/messages"))).toBe(true));
    const sent = calls.find((c) => c.url.endsWith("/messages"));
    expect(sent?.init?.body).toBe(JSON.stringify({ text: "Dalej", model: "opus", effort: "low" }));
  });

  it("zatrzymuje odpowiedź", async () => {
    const messages = [question, message({ id: "a", status: "running" })];
    setup("/agent/c1", "claude-cli", { running: true, messages });
    await userEvent.click(await screen.findByRole("button", { name: "Zatrzymaj" }));
    expect(await screen.findByText("Zatrzymano")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Wyślij" })).toBeDisabled();
  });

  it("dołącza plik bez gubienia wpisanego tekstu", async () => {
    setup("/agent");
    await userEvent.type(screen.getByLabelText("Wiadomość"), "Wczytaj");
    fireEvent.change(screen.getByTestId("agent-files"), {
      target: { files: [new File(["abc"], "a.csv")] },
    });
    expect(await screen.findByText("a.csv")).toBeInTheDocument();
    expect(screen.getByLabelText("Wiadomość")).toHaveValue("Wczytaj");
  });

  it("wyłączony agent prowadzi do Ustawień", async () => {
    setup("/agent", "");
    expect(await screen.findByText(/Agent jest wyłączony/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ustawienia" })).toHaveAttribute("href", "/ustawienia");
    expect(screen.getByLabelText("Wiadomość")).toBeDisabled();
  });
});

describe("ustawienia agenta", () => {
  it("wybór silnika i zapis klucza", async () => {
    let cfg = {
      engine: "",
      claude_model: "",
      api_base_url: "",
      api_model: "",
      effort: "",
      has_api_key: false,
      tool_groups: ["systems"],
      timeout_minutes: 30,
      instructions: "",
      engines: [{ key: "claude-cli" }, { key: "openhands" }],
      groups: [{ key: "systems" }, { key: "objects" }],
    };
    const calls = mockFetch((url, init) => {
      if (url === "/api/agent/models")
        return {
          status: 200,
          body: { engine: cfg.engine, models: [], efforts: ["none", "high"], model: "", effort: "", problem: "Brak listy." },
        };
      if (url.startsWith("/api/agent/status"))
        return { status: 200, body: { engine: cfg.engine, ready: false, version: "", problem: "Podaj adres" } };
      if (init?.method === "PUT") {
        const { api_key, ...patch } = JSON.parse(String(init.body)) as Record<string, unknown>;
        cfg = { ...cfg, ...patch, has_api_key: Boolean(api_key) || cfg.has_api_key };
      }
      return { status: 200, body: cfg };
    });
    renderApp(<AgentSettingsCard />);
    expect(await screen.findByRole("radio", { name: "Wyłączony" })).toBeChecked();
    expect(screen.queryByLabelText("Model")).toBeNull();
    await userEvent.click(screen.getByRole("radio", { name: /OpenHands/ }));
    expect(await screen.findByText("Podaj adres")).toBeInTheDocument();
    // serwer bez listy modeli: nazwę wpisuje się ręcznie
    await userEvent.type(screen.getByRole("combobox", { name: "Model" }), "qwen3");
    fireEvent.mouseDown(await screen.findByRole("option", { name: "qwen3" }));
    await waitFor(() => expect(cfg.api_model).toBe("qwen3"));
    await userEvent.click(screen.getByRole("radio", { name: "Głębokie" }));
    await waitFor(() => expect(cfg.effort).toBe("high"));
    await userEvent.type(screen.getByLabelText("Klucz API"), "tajny");
    await userEvent.tab();
    expect(await screen.findByRole("button", { name: "Usuń klucz" })).toBeInTheDocument();
    expect(screen.getByLabelText("Klucz API")).toHaveValue("");
    await userEvent.click(screen.getByLabelText("Obiekty i rekordy"));
    const last = calls.filter((c) => c.init?.method === "PUT").at(-1);
    expect(last?.init?.body).toBe(JSON.stringify({ tool_groups: ["systems", "objects"] }));
  });
});
