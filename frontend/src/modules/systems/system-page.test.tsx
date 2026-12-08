import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SystemDetailPage } from ".";
import { mockFetch, renderApp } from "../../test/utils";

const SYSTEM = { id: "s1", slug: "sklep", name: "Sklep", description: "", folder: "" };
const ACCESS = {
  system: SYSTEM,
  api_base: "http://localhost:8300",
  brokers: { kafka: "localhost:9092", kafka_error: "", rabbitmq: "", rabbitmq_error: "" },
  services: [
    {
      id: "sv1",
      slug: "towar-rest",
      type: "rest",
      base_url: "/mock/sklep/towar-rest",
      managed_object: "towar",
      fault_mode: "ok",
      endpoints: [
        {
          id: "e1",
          method: "POST",
          path: "/towar",
          url: "/mock/sklep/towar-rest/towar",
          auth_header: "x-token",
          auth_expected: "t",
          publish_topic: "towar-sklep-topic",
          publish_queue: "towar-sklep-queue",
          fault_mode: "ok",
        },
        {
          id: "e2",
          method: "GET",
          path: "/towar/{id}",
          url: "/mock/sklep/towar-rest/towar/{id}",
          auth_header: "",
          auth_expected: "",
          publish_topic: "",
          publish_queue: "",
          fault_mode: "timeout",
        },
      ],
    },
    {
      id: "sv2",
      slug: "faktury",
      type: "soap",
      base_url: "/soap/sklep/faktury",
      fault_mode: "unavailable",
      endpoints: [
        {
          id: "e3",
          method: "POST",
          path: "wystaw",
          url: "/soap/sklep/faktury",
          auth_header: "",
          auth_expected: "",
          publish_topic: "",
          publish_queue: "",
        },
      ],
    },
  ],
  topics: [
    { id: "t1", slug: "towar-sklep-topic", name: "t", system: "sklep", channel: "kafka", managed_object: "towar", config: { partitions: 3, state: "ok" } },
    { id: "t2", slug: "towar-sklep-topic.DLT", name: "d", system: "sklep", channel: "kafka", dead_letter_of: "towar-sklep-topic" },
  ],
  queues: [
    { id: "q1", slug: "towar-sklep-queue", name: "q", system: "sklep", channel: "rabbit", exchange: "towar-sklep-exchange", routing_key: "towar", queue_type: "classic", config: { state: "paused" } },
    { id: "q2", slug: "towar-sklep-queue.dlq", name: "dlq", system: "sklep", channel: "rabbit", dead_letter_of: "towar-sklep-queue" },
  ],
};

describe("SystemDetailPage — kontrakt systemu", () => {
  it("pokazuje po protokołach pełne adresy, klucz, co endpoint publikuje, stan i pochodzenie", async () => {
    mockFetch((url) => {
      if (url.startsWith("/api/folders")) return { status: 200, body: [] };
      if (url.startsWith("/api/objects?system=sklep"))
        return { status: 200, body: [{ key: "towar", name: "Towar", systems: ["sklep"] }] };
      if (url.endsWith("/activity")) return { status: 200, body: [] };
      if (url.endsWith("/access")) return { status: 200, body: ACCESS };
      return { status: 200, body: SYSTEM };
    });
    renderApp(<SystemDetailPage />, "/systemy/sklep", "/systemy/:sysSlug");
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: /^REST/ })).toBeInTheDocument(),
    );
    // bez paska „boxów” (prowadził na pustą trasę); przy każdej sekcji jest „+” dodający usługę albo kanał
    expect(screen.queryByRole("navigation", { name: "Kontrakt" })).not.toBeInTheDocument();
    for (const label of ["Dodaj usługę REST", "Dodaj usługę SOAP", "Dodaj temat", "Dodaj kolejkę"])
      expect(screen.getByRole("button", { name: label })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /^Tematy/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /^Kolejki/ })).toBeInTheDocument();
    // REST: pełny adres usługi do skopiowania, metoda, ścieżka, klucz i publikacja
    expect(screen.getByText("http://localhost:8300/mock/sklep/towar-rest")).toBeInTheDocument();
    const post = screen.getByRole("link", { name: /POST \/towar nagłówek x-token/ });
    expect(post).toHaveAttribute("href", "/systemy/sklep/uslugi/towar-rest/endpointy/e1");
    expect(post).toHaveTextContent("→ towar-sklep-topic + towar-sklep-queue");
    expect(screen.getByRole("link", { name: /GET \/towar\/\{id\}.*timeout/ })).toBeInTheDocument();
    // SOAP: jeden adres POST, usługa w stanie awarii
    expect(screen.getByText("POST http://localhost:8300/soap/sklep/faktury")).toBeInTheDocument();
    expect(screen.getByText("niedostępna")).toBeInTheDocument();
    // Kafka: broker, adresy HTTP, DLT przy temacie
    expect(screen.getByText("localhost:9092")).toBeInTheDocument();
    expect(
      screen.getByText("GET http://localhost:8300/api/topics/towar-sklep-topic/consume?group=moja-grupa"),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "towar-sklep-topic.DLT" })).toBeInTheDocument();
    // Rabbit: exchange → klucz, DLQ, stan wstrzymania, brak brokera
    expect(screen.getByText(/towar-sklep-exchange → towar/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "towar-sklep-queue.dlq" })).toBeInTheDocument();
    expect(screen.getByText("wstrzymany")).toBeInTheDocument();
    expect(screen.getByText(/serwer wyłączony w konfiguracji/)).toBeInTheDocument();
    // pochodzenie zasobów i dane systemu
    expect(screen.getAllByRole("link", { name: "z obiektu towar" }).length).toBeGreaterThan(0);
    expect(await screen.findByText(/wystawia: towar-rest · towar-soap/)).toBeInTheDocument();
    // konfiguracja na górze, bez folderu; nazwa nie jest powtórzona w nagłówku
    expect(screen.getByRole("textbox", { name: "Nazwa systemu" })).toHaveValue("Sklep");
    expect(screen.getByRole("textbox", { name: "Nazwa API" })).toHaveValue("sklep");
    expect(screen.queryByRole("heading", { level: 1 })).not.toBeInTheDocument();
    expect(screen.queryByText(/Te adresy podajesz/)).not.toBeInTheDocument();
  });

  it("zmienia nazwę API systemu i przenosi ekran pod nowy klucz", async () => {
    const calls: string[] = [];
    mockFetch((url, init) => {
      calls.push(`${init?.method ?? "GET"} ${url}`);
      if (init?.method === "PUT") return { status: 200, body: { ...SYSTEM, slug: "butik" } };
      if (url.startsWith("/api/objects")) return { status: 200, body: [] };
      if (url.endsWith("/activity")) return { status: 200, body: [] };
      if (url.endsWith("/access"))
        return { status: 200, body: { ...ACCESS, system: { ...SYSTEM, slug: "butik" } } };
      if (url === "/api/systems/butik") return { status: 200, body: { ...SYSTEM, slug: "butik" } };
      return { status: 200, body: SYSTEM };
    });
    const user = userEvent.setup();
    renderApp(<SystemDetailPage />, "/systemy/sklep", "/systemy/:sysSlug");
    const field = await screen.findByRole("textbox", { name: "Nazwa API" });
    await user.clear(field);
    await user.type(field, "butik");
    await user.tab();
    await waitFor(() => expect(calls).toContain("PUT /api/systems/sklep"));
    // ekran wskakuje pod nowy adres i pole pokazuje nowy klucz
    expect(await screen.findByRole("textbox", { name: "Nazwa API" })).toHaveValue("butik");
  });

  it("zwija sekcję protokołu i przypina obiekt wyszukany na serwerze", async () => {
    const calls: string[] = [];
    mockFetch((url, init) => {
      calls.push(`${init?.method ?? "GET"} ${url}`);
      if (url.startsWith("/api/objects?exclude_system=sklep"))
        return { status: 200, body: url.includes("q=kli") ? [{ key: "klient", name: "Klient", systems: [] }] : [] };
      if (url.startsWith("/api/objects")) return { status: 200, body: [] };
      if (url.endsWith("/activity")) return { status: 200, body: [] };
      if (url.endsWith("/access")) return { status: 200, body: ACCESS };
      if (url.endsWith("/objects")) return { status: 200, body: {} };
      return { status: 200, body: SYSTEM };
    });
    const user = userEvent.setup();
    renderApp(<SystemDetailPage />, "/systemy/sklep", "/systemy/:sysSlug");
    const rest = await screen.findByRole("button", { name: /^REST/ });
    expect(rest).toHaveAttribute("aria-expanded", "true");
    await user.click(rest);
    expect(rest).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("http://localhost:8300/mock/sklep/towar-rest")).not.toBeVisible();
    await user.click(screen.getByRole("button", { name: "Przypnij obiekt" }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByRole("textbox"), "kli");
    await user.click(await within(dialog).findByRole("button", { name: /Klient/ }));
    await waitFor(() => expect(calls).toContain("POST /api/systems/sklep/objects"));
    expect(calls.some((c) => c.includes("limit=21"))).toBe(true);
  });
});

describe("SystemDetailPage — kanały utworzone przez klientów", () => {
  it("przypina temat zadeklarowany klientem Kafki do systemu", async () => {
    const calls: string[] = [];
    mockFetch((url, init) => {
      calls.push(`${init?.method ?? "GET"} ${url}`);
      if (url === "/api/topics") return { status: 200, body: [{ id: "t9", slug: "z-klienta", system: "" }] };
      if (url === "/api/queues") return { status: 200, body: [] };
      if (url.startsWith("/api/objects")) return { status: 200, body: [] };
      if (url.endsWith("/activity")) return { status: 200, body: [] };
      if (url.endsWith("/access")) return { status: 200, body: ACCESS };
      return { status: 200, body: SYSTEM };
    });
    const user = userEvent.setup();
    renderApp(<SystemDetailPage />, "/systemy/sklep", "/systemy/:sysSlug");
    expect(await screen.findByText("z-klienta")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Przypnij do systemu" }));
    await waitFor(() => expect(calls).toContain("PUT /api/topics/z-klienta"));
  });
});
