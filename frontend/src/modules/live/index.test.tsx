import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { LivePage, headerValue, mergeEntries, type LiveEntry } from "./index";
import { tLogMessage } from "./log-en";
import { setLang } from "../../shared/i18n";
import { mockFetch, renderApp } from "../../test/utils";

/** Atrapa EventSource: test sam „wysyła” ramki SSE. */
class FakeSource {
  static CLOSED = 2;
  static last: FakeSource | null = null;
  readyState = 1;
  url: string;
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onmessage: ((ev: { data: string }) => void) | null = null;
  constructor(url: string) {
    this.url = url;
    FakeSource.last = this;
  }
  close() {
    this.readyState = FakeSource.CLOSED;
  }
  push(entry: Partial<LiveEntry>) {
    act(() => this.onmessage?.({ data: JSON.stringify(entry) }));
  }
}

const kafka = (seq: number, channel: string, payload: unknown): Partial<LiveEntry> => ({
  seq,
  at: "2026-12-01T10:00:00.000Z",
  broker: "kafka",
  channel,
  payload,
  partition: 0,
  offset: seq,
  headers: {},
});

function setup() {
  vi.stubGlobal("EventSource", FakeSource);
  mockFetch((url) => {
    if (url === "/api/topics") return { status: 200, body: [{ slug: "zamowienia", system: "sklep" }] };
    if (url === "/api/queues") return { status: 200, body: [{ slug: "faktury", system: "" }] };
    return { status: 404, body: { error: { code: "x", message: url } } };
  });
  renderApp(<LivePage />, "/na-zywo");
  const es = FakeSource.last!;
  act(() => es.onopen?.());
  return es;
}

describe("Na żywo", () => {
  it("pokazuje komunikaty z obu brokerów, najnowsze na górze, i filtruje", async () => {
    const es = setup();
    expect(es.url).toBe("/api/live/stream");
    expect(screen.getByText("Na żywo")).toBeInTheDocument();
    es.push(kafka(1, "zamowienia", { nr: "Z-1" }));
    es.push({ seq: 2, at: "2026-12-01T10:00:01.000Z", broker: "rabbit", channel: "faktury", payload: { nr: "F-1" }, routing_key: "faktury" });

    const items = screen.getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("faktury");
    expect(items[1]).toHaveTextContent("zamowienia");

    await userEvent.click(screen.getByRole("radio", { name: "Tematy" }));
    expect(screen.queryByText(/F-1/)).not.toBeInTheDocument();
    expect(screen.getByText(/Z-1/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("radio", { name: "Kolejki" }));
    await userEvent.type(screen.getByRole("textbox", { name: /Szukaj/ }), "nic-takiego");
    expect(screen.getByText("Nic nie pasuje do filtrów.")).toBeInTheDocument();
  });

  it("filtr systemu i rozwinięcie wiersza z linkiem do kanału", async () => {
    const es = setup();
    es.push(kafka(1, "zamowienia", { nr: "Z-1" }));
    es.push({ seq: 2, at: "2026-12-01T10:00:01.000Z", broker: "rabbit", channel: "faktury", payload: { nr: "F-1" } });
    await waitFor(() => expect(screen.getByRole("radio", { name: "sklep" })).toBeInTheDocument());
    await userEvent.click(screen.getByRole("radio", { name: "sklep" }));
    expect(screen.queryByText(/F-1/)).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /zamowienia/ }));
    expect(screen.getByRole("link", { name: "zamowienia" })).toHaveAttribute("href", "/tematy/zamowienia");
  });

  it("wstrzymanie zbiera nowe w tle, wznowienie je pokazuje", async () => {
    const es = setup();
    es.push(kafka(1, "zamowienia", { nr: "Z-1" }));
    await userEvent.click(screen.getByRole("button", { name: "Wstrzymaj" }));
    es.push(kafka(2, "zamowienia", { nr: "Z-2" }));
    expect(screen.queryByText(/Z-2/)).not.toBeInTheDocument();
    expect(screen.getByText(/1 nowe/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Wznów" }));
    expect(screen.getByText(/Z-2/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Wyczyść widok" }));
    expect(screen.queryByText(/Z-1/)).not.toBeInTheDocument();
  });
});

describe("Na żywo — zdarzenia brokera", () => {
  const log = (seq: number, level: LiveEntry["level"], message: string, channel = ""): Partial<LiveEntry> => ({
    seq,
    at: "2026-12-01T10:00:00.000Z",
    kind: "log",
    broker: "rabbit",
    channel,
    level,
    message,
    client: "amqp:sklep-app@10.0.0.5",
    details: { amqp_channel: 1 },
  });

  it("sama ukryta rutyna protokołu to dalej „czekam na ruch”, nie „nic nie pasuje”", () => {
    const es = setup();
    es.push(log(1, "debug", "Heartbeat", "faktury"));
    expect(screen.getByText(/Czekam na ruch/)).toBeInTheDocument();
    expect(screen.queryByText("Nic nie pasuje do filtrów.")).not.toBeInTheDocument();
  });

  it("pokazuje zdarzenia, rutynę protokołu dopiero po włączeniu szczegółów", async () => {
    const es = setup();
    es.push(log(1, "info", "Połączono: sklep-app (użytkownik guest)"));
    es.push(log(2, "debug", "basic.deliver → ctag1 delivery_tag=1", "faktury"));
    es.push(log(3, "warning", "basic.consume: NOT_FOUND - no queue 'x' (404)"));
    es.push(kafka(4, "zamowienia", { nr: "Z-1" }));

    expect(screen.getByText("Połączono: sklep-app (użytkownik guest)")).toBeInTheDocument();
    expect(screen.getByText("ostrzeżenie")).toBeInTheDocument();
    expect(screen.queryByText(/basic.deliver/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("switch", { name: "Szczegóły protokołu" }));
    expect(screen.getByText(/basic.deliver/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("radio", { name: "zdarzenia serwera" }));
    expect(screen.queryByText(/Z-1/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "komunikaty" }));
    expect(screen.queryByText(/Połączono/)).not.toBeInTheDocument();
    expect(screen.getByText(/Z-1/)).toBeInTheDocument();
    expect(screen.queryByRole("switch")).not.toBeInTheDocument();
  });

  it("rozwinięcie zdarzenia pokazuje klienta i szczegóły", async () => {
    const es = setup();
    es.push(log(1, "info", "queue.declare queue=faktury durable", "faktury"));
    await userEvent.click(screen.getByRole("button", { name: /queue.declare/ }));
    expect(screen.getByText("klient: amqp:sklep-app@10.0.0.5")).toBeInTheDocument();
    expect(screen.getByText(/"amqp_channel": 1/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("link", { name: "faktury" })).toHaveAttribute("href", "/kolejki/faktury"));
  });
});

describe("mergeEntries", () => {
  it("bez duplikatów po seq i z limitem", () => {
    const e = (seq: number) => kafka(seq, "t", seq) as LiveEntry;
    const merged = mergeEntries([e(2), e(1)], [e(2), e(3)]);
    expect(merged.map((x) => x.seq)).toEqual([3, 2, 1]);
    const many = Array.from({ length: 1200 }, (_, i) => e(i + 1));
    expect(mergeEntries([], many)).toHaveLength(1000);
  });
});

describe("tLogMessage", () => {
  it("po polsku bez zmian", () => {
    setLang("pl");
    expect(tLogMessage("Klient się rozłączył")).toBe("Klient się rozłączył");
    expect(tLogMessage("")).toBe("");
  });

  it("znane frazy przetłumaczone po angielsku, reszta (wartości, kody) bez zmian", () => {
    setLang("en");
    expect(tLogMessage("Klient się rozłączył")).toBe("Client disconnected");
    expect(tLogMessage("Nowe połączenie: k7")).toBe("New connection: k7");
    expect(tLogMessage("Nowe połączenie: klient bez client.id")).toBe("New connection: client without client.id");
    expect(tLogMessage("Połączono: sklep (użytkownik guest, vhost /, heartbeat 60 s)")).toBe(
      "Connected: sklep (user guest, vhost /, heartbeat 60s)",
    );
    expect(tLogMessage("Rozłączono sklep, 2 niepotwierdzonych wróciło do kolejek")).toBe(
      "Disconnected sklep, 2 unacknowledged returned to queues",
    );
    expect(tLogMessage("Brak trasy: exchange „ex”, klucz „rk” — komunikat porzucony")).toBe(
      'No route: exchange "ex", key "rk", message dropped',
    );
    expect(tLogMessage("JoinGroup · grupa g1 · generacja 3, lider")).toBe("JoinGroup · group g1 · generation 3, leader");
    expect(tLogMessage("Zamykam połączenie: błąd serwera: boom")).toBe("Closing connection: server error: boom");
    expect(tLogMessage("basic.deliver → c1 delivery_tag=4 (ponownie)")).toBe("basic.deliver → c1 delivery_tag=4 (redelivered)");
    expect(tLogMessage("basic.nack requeue=false bez requeue → DLX/odrzucenie")).toBe(
      "basic.nack requeue=false no requeue → DLX/reject",
    );
    setLang("pl");
  });
});

describe("Na żywo — język angielski", () => {
  beforeEach(() => setLang("en"));
  afterEach(() => setLang("pl"));

  it("zdarzenia brokerów po angielsku i wyszukiwanie po tłumaczeniu", async () => {
    const es = setup();
    es.push({
      seq: 1,
      at: "2026-12-01T10:00:00.000Z",
      kind: "log",
      broker: "kafka",
      level: "info",
      message: "Nowe połączenie: k7",
      client: "kafka:k7@10.0.0.5",
    });
    es.push({
      seq: 2,
      at: "2026-12-01T10:00:01.000Z",
      kind: "log",
      broker: "kafka",
      level: "info",
      message: "Klient się rozłączył",
      client: "kafka:k7@10.0.0.5",
    });

    expect(screen.getByText("New connection: k7")).toBeInTheDocument();
    expect(screen.getByText("Client disconnected")).toBeInTheDocument();
    expect(screen.queryByText(/połączenie|rozłączył/i)).not.toBeInTheDocument();

    await userEvent.type(screen.getByRole("textbox", { name: /Search/ }), "disconnected");
    expect(screen.getByText("Client disconnected")).toBeInTheDocument();
    expect(screen.queryByText("New connection: k7")).not.toBeInTheDocument();
  });
});

describe("headerValue", () => {
  it("pokazuje tablice i obiekty nagłówków jako JSON (x-death), a proste wartości wprost", () => {
    expect(headerValue([{ reason: "rejected", queue: "q" }])).toBe('[{"reason":"rejected","queue":"q"}]');
    expect(headerValue("rejected")).toBe("rejected");
    expect(headerValue(3)).toBe("3");
    expect(headerValue(null)).toBe("null");
  });
});
