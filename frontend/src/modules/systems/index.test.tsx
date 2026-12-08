import { describe, expect, it } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SystemsListPage, SystemDetailPage, type SystemDef } from ".";
import { EndpointEditor } from "./endpoint-editor";
import { mockFetch, renderApp } from "../../test/utils";

const SYSTEM: SystemDef = {
  id: "s1",
  slug: "kamienica",
  name: "Kamienica",
  description: "",
  folder: "",
};

const FOLDER_BODY = [
  {
    id: "f1",
    kind: "system",
    slug: "platnosci",
    parent: "",
    name: "Płatności",
    description: "",
    color: "green",
  },
];

describe("SystemsListPage", () => {
  it("wyświetla systemy z API", async () => {
    mockFetch((url) =>
      url.startsWith("/api/folders")
        ? { status: 200, body: [] }
        : {
            status: 200,
            body: [{ id: "s1", slug: "crm", name: "CRM", description: "", folder: "" }],
          },
    );
    renderApp(<SystemsListPage />, "/systemy");
    await waitFor(() => expect(screen.getByText("CRM")).toBeInTheDocument());
    expect(screen.getByText("crm")).toBeInTheDocument();
  });

  it("pokazuje foldery jak inne kafelki, a w folderze jego zasoby i poziom wyżej", async () => {
    mockFetch((url) =>
      url.startsWith("/api/folders")
        ? { status: 200, body: FOLDER_BODY }
        : {
            status: 200,
            body: [
              { id: "s1", slug: "crm", name: "CRM", description: "", folder: "" },
              { id: "s2", slug: "bank", name: "Bank", description: "", folder: "platnosci" },
            ],
          },
    );
    renderApp(<SystemsListPage />, "/systemy");
    await waitFor(() => expect(screen.getByText("CRM")).toBeInTheDocument());
    // w głównym wykazie: kafelka foldera i system bez foldera, zasób z foldera ukryty
    expect(screen.getByRole("button", { name: /Płatności 1/ })).toBeInTheDocument();
    expect(screen.queryByText("Bank")).not.toBeInTheDocument();
    // wejście w folder: jego zawartość plus kafelka nadrzędna
    await userEvent.click(screen.getByRole("button", { name: /Płatności 1/ }));
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "Płatności" })).toBeInTheDocument(),
    );
    expect(screen.getByText("Bank")).toBeInTheDocument();
    expect(screen.queryByText("CRM")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Wszystkie/ })).toBeInTheDocument();
  });

  it("przenosi system na folder przez drag i drop", async () => {
    const calls = mockFetch((url) =>
      url.startsWith("/api/folders")
        ? { status: 200, body: FOLDER_BODY }
        : {
            status: 200,
            body: [{ id: "s1", slug: "crm", name: "CRM", description: "", folder: "" }],
          },
    );
    renderApp(<SystemsListPage />, "/systemy");
    await waitFor(() => expect(screen.getByText("CRM")).toBeInTheDocument());
    fireEvent.dragStart(screen.getByText("CRM").closest("li")!);
    fireEvent.drop(screen.getByText("Płatności").closest("li")!);
    await waitFor(() =>
      expect(
        calls.some(
          (c) =>
            c.init?.method === "PUT" &&
            c.url === "/api/systems/crm" &&
            JSON.parse(String(c.init?.body)).folder === "platnosci",
        ),
      ).toBe(true),
    );
  });
});

describe("SystemDetailPage", () => {
  it("zmienia nazwę systemu w miejscu i pokazuje ścieżkę", async () => {
    const calls = mockFetch((url, init) => {
      if (url.startsWith("/api/folders")) return { status: 200, body: [] };
      if (url === "/api/objects") return { status: 200, body: [] };
      if (url.endsWith("/activity")) return { status: 200, body: [] };
      if (url.endsWith("/access"))
        return { status: 200, body: { system: SYSTEM, services: [], topics: [], queues: [] } };
      if (url.endsWith("/services")) return { status: 200, body: [] };
      if (init?.method === "PUT")
        return { status: 200, body: { ...SYSTEM, name: "Kamienica A" } };
      return { status: 200, body: SYSTEM };
    });
    renderApp(<SystemDetailPage />, "/systemy/kamienica", "/systemy/:sysSlug");
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: "Nazwa systemu" })).toHaveValue("Kamienica"),
    );
    expect(screen.getByRole("link", { name: "Systemy" })).toBeInTheDocument();
    const input = screen.getByRole("textbox", { name: "Nazwa systemu" });
    await userEvent.clear(input);
    await userEvent.keyboard("Kamienica A");
    await userEvent.tab();
    await waitFor(() =>
      expect(screen.getByText("Kamienica A", { selector: '[aria-current="page"]' })).toBeInTheDocument(),
    );
    const put = calls.find((c) => c.init?.method === "PUT");
    expect(JSON.parse(String(put?.init?.body))).toEqual({ name: "Kamienica A" });
  });

  it("usuwa system dopiero po potwierdzeniu", async () => {
    const calls = mockFetch((url) => {
      if (url.startsWith("/api/folders")) return { status: 200, body: [] };
      if (url === "/api/objects") return { status: 200, body: [] };
      if (url.endsWith("/activity")) return { status: 200, body: [] };
      if (url.endsWith("/services")) return { status: 200, body: [] };
      if (url.endsWith("/access"))
        return { status: 200, body: { system: SYSTEM, services: [], topics: [], queues: [] } };
      return { status: 200, body: SYSTEM };
    });
    renderApp(<SystemDetailPage />, "/systemy/kamienica", "/systemy/:sysSlug");
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: "Nazwa systemu" })).toHaveValue("Kamienica"),
    );
    await userEvent.click(screen.getByRole("button", { name: "Usuń system" }));
    expect(calls.some((c) => c.init?.method === "DELETE")).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Usuń" }));
    await waitFor(() =>
      expect(calls.some((c) => c.init?.method === "DELETE")).toBe(true),
    );
  });

  it("przypina istniejący obiekt do systemu z wyboru w oknie", async () => {
    const calls = mockFetch((url) => {
      if (url.startsWith("/api/folders")) return { status: 200, body: [] };
      if (url.startsWith("/api/objects?exclude_system=kamienica"))
        return { status: 200, body: [{ key: "klient", name: "Klient", systems: [] }] };
      if (url.startsWith("/api/objects")) return { status: 200, body: [] };
      if (url.endsWith("/activity")) return { status: 200, body: [] };
      if (url.endsWith("/services")) return { status: 200, body: [] };
      if (url.endsWith("/access"))
        return { status: 200, body: { system: SYSTEM, services: [], topics: [], queues: [] } };
      return { status: 200, body: SYSTEM };
    });
    renderApp(<SystemDetailPage />, "/systemy/kamienica", "/systemy/:sysSlug");
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: "Nazwa systemu" })).toHaveValue("Kamienica"),
    );
    await userEvent.click(screen.getByRole("button", { name: "Przypnij obiekt" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.click(await within(dialog).findByRole("button", { name: /Klient/ }));
    await waitFor(() =>
      expect(
        calls.some(
          (c) =>
            c.init?.method === "POST" &&
            c.url === "/api/systems/kamienica/objects" &&
            JSON.parse(String(c.init?.body)).key === "klient",
        ),
      ).toBe(true),
    );
  });

  it("pokazuje, kto się łączy z systemem", async () => {
    mockFetch((url) => {
      if (url.startsWith("/api/folders")) return { status: 200, body: [] };
      if (url === "/api/objects") return { status: 200, body: [] };
      if (url.includes("/activity"))
        return {
          status: 200,
          body: [
            {
              at: "2026-11-28T10:00:00+00:00",
              kind: "rest",
              client: "10.0.0.9",
              target: "POST /klient",
              status: 201,
            },
            {
              at: "2026-11-28T09:00:00+00:00",
              kind: "kafka",
              client: "klient-zewn.",
              target: "klient-aml-topic",
              status: null,
            },
          ],
        };
      if (url.endsWith("/services")) return { status: 200, body: [] };
      if (url.endsWith("/access"))
        return { status: 200, body: { system: SYSTEM, services: [], topics: [], queues: [] } };
      return { status: 200, body: SYSTEM };
    });
    renderApp(<SystemDetailPage />, "/systemy/kamienica", "/systemy/:sysSlug");
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "Kto się łączy" })).toBeInTheDocument(),
    );
    expect(screen.getByText("POST /klient")).toBeInTheDocument();
    expect(screen.getByText(/10\.0\.0\.9/)).toBeInTheDocument();
    expect(screen.getByText("klient-aml-topic")).toBeInTheDocument();
    expect(screen.getByText("201")).toBeInTheDocument();
  });
});

describe("EndpointEditor", () => {
  it("wczytuje endpoint po identyfikatorze i zapisuje zmiany", async () => {
    const ep = {
      id: "e1",
      service_id: "sv1",
      method: "POST",
      path: "/call",
      spec: { success: { status: 200, body: {} } },
    };
    const calls = mockFetch((url, init) => {
      if (init?.method === "PUT") return { status: 200, body: ep };
      return { status: 200, body: url.endsWith("/e1") ? ep : [SYSTEM] };
    });
    renderApp(
      <EndpointEditor />,
      "/systemy/kamienica/uslugi/domofon/endpointy/e1",
      "/systemy/:sysSlug/uslugi/:svcSlug/endpointy/:epId",
    );
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: "Ścieżka" })).toHaveValue("/call"),
    );
    expect(screen.getByRole("link", { name: "domofon" })).toHaveAttribute(
      "href",
      "/systemy/kamienica/uslugi/domofon",
    );
    await userEvent.clear(screen.getByRole("textbox", { name: "Ścieżka" }));
    await userEvent.keyboard("/polaczenie");
    await userEvent.click(screen.getByRole("button", { name: "Zapisz" }));
    const put = calls.find((c) => c.init?.method === "PUT");
    expect(put?.url).toBe("/api/endpoints/e1");
    expect(JSON.parse(String(put?.init?.body))).toMatchObject({ path: "/polaczenie" });
  });

  it("przełącza endpoint w stan awarii także, gdy jest tylko do podglądu", async () => {
    const ep = {
      id: "e2",
      service_id: "sv1",
      method: "GET",
      path: "/towar",
      readonly: true,
      spec: { success: { status: 200, body: {} } },
    };
    const calls = mockFetch((url, init) => {
      if (url === "/api/endpoints/e2/fault" && init?.method === "PUT") {
        // odzwierciedla żądany tryb, tak jak backend; status bez własnego = domyślny trybu
        const body = JSON.parse(String(init?.body));
        return {
          status: 200,
          body: { ...ep, spec: { ...ep.spec, fault: { mode: body.mode } } },
        };
      }
      return { status: 200, body: url.endsWith("/e2") ? ep : [SYSTEM] };
    });
    renderApp(
      <EndpointEditor />,
      "/systemy/kamienica/uslugi/towar-rest/endpointy/e2",
      "/systemy/:sysSlug/uslugi/:svcSlug/endpointy/:epId",
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole("radio", { name: "permanentny błąd" }));
    await waitFor(() => expect(calls.some((c) => c.url === "/api/endpoints/e2/fault")).toBe(true));
    const put = calls.find((c) => c.url === "/api/endpoints/e2/fault");
    expect(JSON.parse(String(put?.init?.body))).toMatchObject({ mode: "error" });
    expect(await screen.findByRole("radio", { name: "permanentny błąd" })).toHaveAttribute(
      "aria-checked",
      "true",
    );
    // pole statusu ma podpowiedź, więc dopasowanie po podciągach; wartość = domyślna trybu
    const status = screen.getByRole("textbox", { name: /Status HTTP/ });
    expect(status).toHaveValue("500");
    // przełączenie trybu pokazuje domyślne tego trybu, nie wartości poprzedniego
    await user.click(await screen.findByRole("radio", { name: "niedostępna" }));
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: /Status HTTP/ })).toHaveValue("503"),
    );
  });
});
