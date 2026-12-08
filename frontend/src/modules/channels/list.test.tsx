import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { EventDetailPage, TopicsListPage } from "../events";
import { QueuesListPage } from "../queues";
import { mockFetch, renderApp } from "../../test/utils";

const TOPICS = [
  { id: "t1", slug: "zamowienia", name: "Zamówienia", system: "sklep", channel: "kafka" },
  { id: "t2", slug: "z-admina", name: "z-admina", system: "", channel: "kafka" },
  { id: "t3", slug: "platnosci", name: "Płatności", system: "bank", channel: "kafka" },
];

describe("menu Tematy i Kolejki", () => {
  it("pokazuje wszystkie tematy i filtruje tekstem oraz systemem", async () => {
    mockFetch((url) =>
      url === "/api/topics"
        ? { status: 200, body: TOPICS }
        : { status: 404, body: { error: { code: "x", message: url } } },
    );
    renderApp(<TopicsListPage />, "/tematy");
    await waitFor(() => expect(screen.getByText("Zamówienia")).toBeInTheDocument());
    expect(screen.getByText("Płatności")).toBeInTheDocument();
    expect(screen.getByText("z-admina")).toBeInTheDocument();
    // menu już pokazuje bieżącą pozycję — strona nie powtarza nazwy sekcji
    expect(screen.queryByRole("heading", { name: "Tematy" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("radio", { name: "bez systemu" }));
    expect(screen.getByText("z-admina")).toBeInTheDocument();
    expect(screen.queryByText("Zamówienia")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("radio", { name: "wszystkie" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Szukaj po nazwie lub kluczu" }), "plat");
    expect(screen.getByText("Płatności")).toBeInTheDocument();
    expect(screen.queryByText("Zamówienia")).not.toBeInTheDocument();
  });

  it("temat bez systemu otwiera się spod menu Tematy", async () => {
    mockFetch((url) => {
      if (url === "/api/topics") return { status: 200, body: TOPICS };
      if (url.endsWith("/events") || url.endsWith("/groups")) return { status: 200, body: [] };
      return { status: 404, body: { error: { code: "x", message: url } } };
    });
    renderApp(<EventDetailPage />, "/tematy/z-admina", "/tematy/:topicSlug");
    await waitFor(() => expect(screen.getByRole("heading", { name: "z-admina" })).toBeInTheDocument());
    expect(screen.getByRole("link", { name: "Tematy" })).toHaveAttribute("href", "/tematy");
  });

  it("pokazuje kolejki z brokera", async () => {
    mockFetch((url) =>
      url === "/api/queues"
        ? {
            status: 200,
            body: [{ id: "q1", slug: "z-klienta", name: "z-klienta", system: "", channel: "rabbitmq" }],
          }
        : { status: 404, body: { error: { code: "x", message: url } } },
    );
    renderApp(<QueuesListPage />, "/kolejki");
    await waitFor(() => expect(screen.getByText("z-klienta")).toBeInTheDocument());
  });

  it("przy pustej liście nie pokazuje wyszukiwarki — wystarczy sam nagłówek", async () => {
    mockFetch((url) =>
      url === "/api/topics"
        ? { status: 200, body: [] }
        : { status: 404, body: { error: { code: "x", message: url } } },
    );
    renderApp(<TopicsListPage />, "/tematy");
    await waitFor(() => expect(screen.getByText("Brak pozycji")).toBeInTheDocument());
    expect(screen.queryByRole("textbox", { name: "Szukaj po nazwie lub kluczu" })).not.toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: "wszystkie" })).not.toBeInTheDocument();
  });

  it("filtr bez trafień trzyma wyszukiwarkę i mówi, że nic nie pasuje", async () => {
    mockFetch((url) =>
      url === "/api/topics"
        ? { status: 200, body: TOPICS }
        : { status: 404, body: { error: { code: "x", message: url } } },
    );
    renderApp(<TopicsListPage />, "/tematy");
    const box = await waitFor(() => screen.getByRole("textbox", { name: "Szukaj po nazwie lub kluczu" }));
    await userEvent.type(box, "nie-ma-takiego-tematu");
    expect(screen.getByText("Nic nie pasuje do wyszukiwania.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Szukaj po nazwie lub kluczu" })).toBeInTheDocument();
  });
});
