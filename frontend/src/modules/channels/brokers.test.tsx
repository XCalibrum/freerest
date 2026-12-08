import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BrokersCard } from ".";
import { McpServersList } from "../mcp";
import { mockFetch, renderApp } from "../../test/utils";

const DOWN = {
  kafka: "",
  kafka_error: "",
  rabbitmq: "",
  rabbitmq_error: "port 5672 zajęty albo niedostępny: bind",
};
const UP = { kafka: "", kafka_error: "", rabbitmq: "amqp://guest:guest@pc:5672/", rabbitmq_error: "" };

describe("BrokersCard — Ustawienia", () => {
  it("pokazuje włączone serwery MCP z adresami, bez wyłączonych łączników", async () => {
    mockFetch((url) => {
      if (url === "/api/brokers") return { status: 200, body: UP };
      if (url === "/api/systems") return { status: 200, body: [{ slug: "crm", name: "CRM", mcp_enabled: true }] };
      if (url === "/api/connectors")
        return { status: 200, body: [{ slug: "most", name: "Most", mcp_enabled: true, enabled: false }] };
      if (url === "/api/mcp/system/crm") return { status: 200, body: { url: "http://pc:8300/mcp/system/crm" } };
      return { status: 404, body: {} };
    });
    renderApp(<BrokersCard extra={<McpServersList />} />);
    expect(await screen.findByText("http://pc:8300/mcp/system/crm")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "CRM" })).toHaveAttribute("href", "/systemy/crm");
    expect(screen.queryByText("Most")).not.toBeInTheDocument();
  });

  it("pokazuje błąd zajętego portu, a „Uruchom ponownie serwery” podnosi broker", async () => {
    const calls = mockFetch((url) => {
      if (url === "/api/brokers") return { status: 200, body: DOWN };
      if (url === "/api/brokers/restart") return { status: 200, body: UP };
      return { status: 404, body: {} };
    });
    renderApp(<BrokersCard />);
    expect(await screen.findByText(/port 5672 zajęty/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Uruchom ponownie serwery" }));
    expect(await screen.findByText("amqp://guest:guest@pc:5672/")).toBeInTheDocument();
    expect(screen.queryByText(/port 5672 zajęty/)).not.toBeInTheDocument();
    const restart = calls.find((c) => c.url === "/api/brokers/restart");
    expect(restart?.init?.method).toBe("POST");
  });
});
