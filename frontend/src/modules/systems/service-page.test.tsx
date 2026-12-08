import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ServiceDetailPage } from "./service-page";
import { mockFetch, renderApp } from "../../test/utils";
import { soapPreview } from "./soap-preview";

const SERVICE = {
  id: "sv1",
  slug: "konta",
  type: "soap",
  description: "",
  delay: "",
  fault_enabled: false,
  auth_fault_enabled: false,
  fault_mode: "ok",
};

describe("ServiceDetailPage", () => {
  it("zmienia nazwę usługi, a typu nie da się przełączyć", async () => {
    const calls = mockFetch((url, init) => {
      if (url === "/api/services/sv1" && init?.method === "PUT")
        return { status: 200, body: { ...SERVICE, slug: "rachunki" } };
      if (url.endsWith("/services")) return { status: 200, body: [SERVICE] };
      if (url.endsWith("/endpoints")) return { status: 200, body: [] };
      return { status: 200, body: [] };
    });
    renderApp(<ServiceDetailPage />, "/systemy/bank/uslugi/konta", "/systemy/:sysSlug/uslugi/:svcSlug");
    const name = await screen.findByRole("textbox", { name: "Nazwa (część adresu)" });
    expect(screen.queryByRole("radio", { name: "rest" })).not.toBeInTheDocument();
    expect(screen.getByText("SOAP")).toBeInTheDocument();
    await userEvent.clear(name);
    await userEvent.keyboard("rachunki");
    await userEvent.tab();
    await waitFor(() => expect(calls.some((c) => c.init?.method === "PUT")).toBe(true));
    const put = calls.find((c) => c.init?.method === "PUT");
    expect(JSON.parse(String(put?.init?.body))).toEqual({ slug: "rachunki" });
  });
});

describe("soapPreview", () => {
  it("buduje kopertę z pól JSON jak backend", () => {
    const xml = soapPreview("getKonto", '{"numer": "123", "wlasciciel": {"imie": "Anna"}, "tagi": ["a", "b"]}');
    expect(xml).toContain("<ns:getKontoResponse>");
    expect(xml).toContain("<ns:numer>123</ns:numer>");
    expect(xml).toMatch(/<ns:wlasciciel>\s*<ns:imie>Anna<\/ns:imie>\s*<\/ns:wlasciciel>/);
    expect(xml.match(/<ns:tagi>/g)).toHaveLength(2);
    expect(soapPreview("x", "{zly")).toBe("Niepoprawny JSON.");
  });
});
