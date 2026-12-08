import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ObjectDetailPage, ObjectRecordsPage, ObjectsListPage } from ".";
import { mockFetch, renderApp } from "../../test/utils";

describe("ObjectsListPage", () => {
  it("wyświetla obiekty z API", async () => {
    mockFetch((url) =>
      url.startsWith("/api/folders")
        ? { status: 200, body: [] }
        : {
            status: 200,
            body: [
              {
                id: "o1",
                key: "klient",
                name: "Klient",
                description: "",
                folder: "",
                systems: [],
                fields: [],
              },
            ],
          },
    );
    renderApp(<ObjectsListPage />, "/obiekty");
    await waitFor(() => expect(screen.getByText("Klient (klient)")).toBeInTheDocument());
    expect(screen.getByText(/brak/i)).toBeInTheDocument();
  });
});

const DEF = {
  id: "o1",
  key: "klient",
  name: "Klient",
  description: "",
  folder: "",
  systems: [],
  fields: [
    { key: "imie", label: "Imię", type: "text", required: false, unique: false, masked: false },
    { key: "pin", label: "PIN", type: "text", required: false, unique: false, masked: true },
  ],
};
const REC = { id: "r1", data: { imie: "Anna", pin: "****" } };

describe("ObjectDetailPage", () => {
  it("pokazuje definicję i prowadzi do rekordów zamiast mieszać je na jednym ekranie", async () => {
    mockFetch((url) => {
      if (url === "/api/objects/klient") return { status: 200, body: DEF };
      return { status: 200, body: [] };
    });
    renderApp(<ObjectDetailPage />, "/obiekty/klient", "/obiekty/:key");
    expect(await screen.findByText("Imię")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Pokaż rekordy" })).toHaveAttribute("href", "/obiekty/klient/rekordy");
    expect(screen.queryByRole("button", { name: "Dodaj rekord" })).not.toBeInTheDocument();
  });
});

describe("ObjectDetailPage — edycja pól", () => {
  it("edytuje jedno pole w oknie z regułą walidacji, bez wyboru folderu", async () => {
    const calls = mockFetch((url, init) => {
      if (url === "/api/objects/o1" && init?.method === "PUT") {
        const body = JSON.parse(String(init.body)) as { fields: unknown[] };
        return { status: 200, body: { ...DEF, fields: body.fields } };
      }
      if (url === "/api/objects/klient") return { status: 200, body: DEF };
      return { status: 200, body: [] };
    });
    renderApp(<ObjectDetailPage />, "/obiekty/klient", "/obiekty/:key");
    await userEvent.click(await screen.findByRole("button", { name: "Edytuj pole: Imię" }));
    const dialog = screen.getByRole("dialog");
    // okno dotyczy tylko tego pola; folder nie jest częścią edycji
    expect(within(dialog).queryByText(/folder/i)).not.toBeInTheDocument();
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Min. długość" }), "2");
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Komunikat błędu" }), "Za krótkie");
    await userEvent.click(within(dialog).getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.init?.method === "PUT")).toBe(true));
    const put = calls.find((c) => c.init?.method === "PUT")!;
    const sent = JSON.parse(String(put.init?.body)) as { fields: { key: string; rules?: unknown }[] };
    expect(sent.fields.map((f) => f.key)).toEqual(["imie", "pin"]);
    expect(sent.fields[0].rules).toEqual({ min_length: 2, message: "Za krótkie" });
    expect(sent.fields[1].rules).toBeUndefined();
  });

  it("zmienia klucz istniejącego pola: najpierw migracja na serwerze, potem zapis pól", async () => {
    const renamed = { ...DEF, fields: DEF.fields.map((f) => (f.key === "imie" ? { ...f, key: "first_name" } : f)) };
    const calls = mockFetch((url, init) => {
      if (url === "/api/objects/o1/fields/imie/rename") return { status: 200, body: renamed };
      if (url === "/api/objects/o1" && init?.method === "PUT") {
        const body = JSON.parse(String(init.body)) as { fields: unknown[] };
        return { status: 200, body: { ...renamed, fields: body.fields } };
      }
      if (url === "/api/objects/klient") return { status: 200, body: DEF };
      return { status: 200, body: [] };
    });
    renderApp(<ObjectDetailPage />, "/obiekty/klient", "/obiekty/:key");
    await userEvent.click(await screen.findByRole("button", { name: "Edytuj pole: Imię" }));
    const dialog = screen.getByRole("dialog");
    const key = within(dialog).getByRole("textbox", { name: "Klucz (nazwa w API)" });
    await userEvent.clear(key);
    await userEvent.type(key, "first_name");
    expect(within(dialog).getByText(/przeniesie wartości w rekordach/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.init?.method === "PUT")).toBe(true));
    const rename = calls.findIndex((c) => c.url === "/api/objects/o1/fields/imie/rename");
    const put = calls.findIndex((c) => c.init?.method === "PUT");
    expect(rename).toBeGreaterThanOrEqual(0);
    expect(rename).toBeLessThan(put);
    expect(JSON.parse(String(calls[rename].init?.body))).toEqual({ key: "first_name" });
    const sent = JSON.parse(String(calls[put].init?.body)) as { fields: { key: string }[] };
    expect(sent.fields.map((f) => f.key)).toEqual(["first_name", "pin"]);
  });
});

describe("ObjectDetailPage — identyfikator na wierszu pola", () => {
  it("przełącznik na wierszu pola ustawia identyfikator i unikalne jednym zapisem", async () => {
    const calls = mockFetch((url, init) => {
      if (url === "/api/objects/o1" && init?.method === "PUT") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        return { status: 200, body: { ...DEF, ...body } };
      }
      if (url === "/api/objects/klient") return { status: 200, body: DEF };
      return { status: 200, body: [] };
    });
    renderApp(<ObjectDetailPage />, "/obiekty/klient", "/obiekty/:key");
    const row = (await screen.findByText("Imię")).closest("tr")!;
    await userEvent.click(within(row).getByRole("switch", { name: /Identyfikator w adresie/ }));
    await waitFor(() => expect(calls.some((c) => c.init?.method === "PUT")).toBe(true));
    const put = calls.find((c) => c.init?.method === "PUT")!;
    const sent = JSON.parse(String(put.init?.body)) as {
      id_field: string;
      fields: { key: string; unique: boolean }[];
    };
    expect(sent.id_field).toBe("imie");
    expect(sent.fields.find((f) => f.key === "imie")).toMatchObject({ unique: true });
    expect(sent.fields.find((f) => f.key === "pin")).toMatchObject({ unique: false });
  });

  it("przełącznik na wierszu pola zdejmie identyfikator", async () => {
    const DEF_ID = { ...DEF, id_field: "imie" };
    const calls = mockFetch((url, init) => {
      if (url === "/api/objects/o1" && init?.method === "PUT") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        return { status: 200, body: { ...DEF_ID, ...body } };
      }
      if (url === "/api/objects/klient") return { status: 200, body: DEF_ID };
      return { status: 200, body: [] };
    });
    renderApp(<ObjectDetailPage />, "/obiekty/klient", "/obiekty/:key");
    const row = (await screen.findByText("Imię")).closest("tr")!;
    const sw = within(row).getByRole("switch", { name: /Identyfikator w adresie/ });
    expect(sw).toBeChecked();
    await userEvent.click(sw);
    await waitFor(() => expect(calls.some((c) => c.init?.method === "PUT")).toBe(true));
    const put = calls.find((c) => c.init?.method === "PUT")!;
    expect(JSON.parse(String(put.init?.body))).toEqual({ id_field: "" });
  });
});

describe("ObjectDetailPage — identyfikator z okna pola", () => {
  it("przełącznik w oknie pola ustawia je jako identyfikator i unikalne", async () => {
    const calls = mockFetch((url, init) => {
      if (url === "/api/objects/o1" && init?.method === "PUT") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        return { status: 200, body: { ...DEF, ...body } };
      }
      if (url === "/api/objects/klient") return { status: 200, body: DEF };
      return { status: 200, body: [] };
    });
    renderApp(<ObjectDetailPage />, "/obiekty/klient", "/obiekty/:key");
    await userEvent.click(await screen.findByRole("button", { name: "Edytuj pole: Imię" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.click(within(dialog).getByRole("switch", { name: "Identyfikator w adresie" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.filter((c) => c.init?.method === "PUT")).toHaveLength(2));
    const [fieldsPut, idPut] = calls.filter((c) => c.init?.method === "PUT");
    const sent = JSON.parse(String(fieldsPut.init?.body)) as { fields: { key: string; unique: boolean }[] };
    expect(sent.fields[0]).toMatchObject({ key: "imie", unique: true });
    expect(JSON.parse(String(idPut.init?.body))).toEqual({ id_field: "imie" });
  });
});

describe("ObjectRecordsPage", () => {
  it("edytuje rekord z okna i wysyła tylko pola niezmaskowane", async () => {
    const calls = mockFetch((url, init) => {
      const method = (init?.method ?? "GET").toUpperCase();
      if (url === "/api/objects/klient/exposure") return { status: 200, body: {} };
      if (url.startsWith("/api/objects/klient/records?offset=0&limit=51") && method === "GET")
        return { status: 200, body: [REC] };
      if (url === "/api/objects/records/r1" && method === "PATCH")
        return { status: 200, body: REC };
      if (url === "/api/objects/klient") return { status: 200, body: DEF };
      return { status: 404, body: { error: { code: "test.unhandled", message: url } } };
    });
    renderApp(<ObjectRecordsPage />, "/obiekty/klient/rekordy", "/obiekty/:key/rekordy");
    await waitFor(() => expect(screen.getByText(/Anna/)).toBeInTheDocument());
    await userEvent.click(screen.getByRole("button", { name: "Edytuj rekord" }));
    const input = within(screen.getByRole("dialog")).getByRole("textbox", { name: "Imię" });
    // wstępne wypełnienie z rekordu
    expect(input).toHaveValue("Anna");
    await userEvent.clear(input);
    await userEvent.keyboard("Ewa");
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Zapisz" }));
    const patch = calls.find((c) => c.init?.method === "PATCH");
    expect(patch?.url).toBe("/api/objects/records/r1");
    // zamaskowane pole nie wraca w treści — backend scala zmianę z prawdziwą wartością
    expect(JSON.parse(String(patch?.init?.body))).toEqual({ imie: "Ewa" });
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("odłącza obiekt od systemu po potwierdzeniu, nie usuwając go", async () => {
    const scoped = { ...DEF, systems: ["kamienica"] };
    const calls = mockFetch((url, init) => {
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.startsWith("/api/objects/klient/exposure"))
        return {
          status: 200,
          body: { system: "kamienica", rest: null, soap: null, topic: null, queue: null },
        };
      if (url.startsWith("/api/objects/klient/records")) return { status: 200, body: [] };
      if (url === "/api/objects/klient") return { status: 200, body: scoped };
      if (method === "DELETE" && url === "/api/systems/kamienica/objects/klient")
        return { status: 200, body: { ok: true } };
      return { status: 404, body: { error: { code: "test.unhandled", message: url } } };
    });
    renderApp(
      <ObjectDetailPage />,
      "/systemy/kamienica/obiekty/klient",
      "/systemy/:sysSlug/obiekty/:key",
    );
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: "Etykieta" })).toBeInTheDocument(),
    );
    await userEvent.click(screen.getByRole("button", { name: "Odłącz od systemu" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Usuń" }));
    await waitFor(() =>
      expect(
        calls.some(
          (c) =>
            c.init?.method === "DELETE" && c.url === "/api/systems/kamienica/objects/klient",
        ),
      ).toBe(true),
    );
    // nikt nie skasował samego obiektu
    expect(calls.some((c) => c.init?.method === "DELETE" && c.url === "/api/objects/o1")).toBe(false);
  });
});

  it("pokazuje rekordy w tabeli: kolumny to pola obiektu, nie zrzut JSON", async () => {
    mockFetch((url, init) => {
      const method = (init?.method ?? "GET").toUpperCase();
      if (url === "/api/objects/klient/exposure") return { status: 200, body: {} };
      if (url.startsWith("/api/objects/klient/records") && method === "GET") return { status: 200, body: [REC] };
      if (url === "/api/objects/klient") return { status: 200, body: DEF };
      return { status: 404, body: { error: { code: "test.unhandled", message: url } } };
    });
    renderApp(<ObjectRecordsPage />, "/obiekty/klient/rekordy", "/obiekty/:key/rekordy");
    expect(await screen.findByRole("columnheader", { name: "Imię" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "PIN" })).toBeInTheDocument();
    expect(screen.getByText("Anna")).toBeInTheDocument();
    expect(screen.queryByText(/"imie"/)).not.toBeInTheDocument();
  });

  it("podświetla pole, które nie przeszło walidacji, i czyści błąd po zmianie", async () => {
    mockFetch((url, init) => {
      const method = (init?.method ?? "GET").toUpperCase();
      if (url === "/api/objects/klient/exposure") return { status: 200, body: {} };
      if (url.startsWith("/api/objects/klient/records") && method === "GET") return { status: 200, body: [] };
      if (url === "/api/objects/klient/records" && method === "POST")
        return {
          status: 400,
          body: {
            error: {
              code: "objects.validation",
              message: "Dane nie przeszły walidacji.",
              issues: ["pole „Imię” jest wymagane"],
            },
          },
        };
      if (url === "/api/objects/klient") return { status: 200, body: DEF };
      return { status: 404, body: { error: { code: "test.unhandled", message: url } } };
    });
    renderApp(<ObjectRecordsPage />, "/obiekty/klient/rekordy", "/obiekty/:key/rekordy");
    await userEvent.click(await screen.findByRole("button", { name: "Dodaj rekord" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Dodaj rekord" }));
    const imie = within(dialog).getByRole("textbox", { name: "Imię" });
    await waitFor(() => expect(imie).toHaveAttribute("aria-invalid", "true"));
    expect(within(dialog).getByText("pole „Imię” jest wymagane")).toBeInTheDocument();
    expect(within(dialog).getByRole("textbox", { name: "PIN" })).not.toHaveAttribute("aria-invalid");
    await userEvent.type(imie, "Anna");
    await waitFor(() => expect(imie).not.toHaveAttribute("aria-invalid"));
    expect(within(dialog).queryByText("pole „Imię” jest wymagane")).not.toBeInTheDocument();
  });

  it("pole referencji to lookup: szuka rekordów wskazanego obiektu i zapisuje id wybranego", async () => {
    const ZAMOWIENIE = {
      id: "o2",
      key: "zamowienie",
      name: "Zamówienie",
      description: "",
      folder: "",
      systems: [],
      fields: [{ key: "klient", label: "Klient", type: "reference", reference: "klient", required: true, unique: false, masked: false }],
    };
    const calls = mockFetch((url, init) => {
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.startsWith("/api/objects/zamowienie/records") && method === "GET") return { status: 200, body: [] };
      if (url.startsWith("/api/objects/klient/records?limit=20&q=") && method === "GET")
        return { status: 200, body: [REC] };
      if (url === "/api/objects/zamowienie/records" && method === "POST") return { status: 200, body: {} };
      if (url === "/api/objects/zamowienie") return { status: 200, body: ZAMOWIENIE };
      if (url === "/api/objects/klient") return { status: 200, body: DEF };
      return { status: 404, body: { error: { code: "test.unhandled", message: url } } };
    });
    renderApp(<ObjectRecordsPage />, "/obiekty/zamowienie/rekordy", "/obiekty/:key/rekordy");
    await userEvent.click(await screen.findByRole("button", { name: "Dodaj rekord" }));
    const dialog = screen.getByRole("dialog");
    const box = await within(dialog).findByRole("combobox", { name: /Klient/ });
    await userEvent.click(box);
    await userEvent.keyboard("ann");
    await userEvent.click(await within(dialog).findByRole("option", { name: /Anna/ }));
    expect(calls.some((c) => c.url === "/api/objects/klient/records?limit=20&q=ann")).toBe(true);
    expect(box).toHaveValue("Anna");
    await userEvent.click(within(dialog).getByRole("button", { name: "Dodaj rekord" }));
    const post = calls.find((c) => c.init?.method === "POST");
    expect(JSON.parse(String(post?.init?.body))).toEqual({ klient: "r1" });
  });

  it("usuwa rekord dopiero po potwierdzeniu", async () => {
    const calls = mockFetch((url, init) => {
      const method = (init?.method ?? "GET").toUpperCase();
      if (url === "/api/objects/klient/exposure") return { status: 200, body: {} };
      if (url.startsWith("/api/objects/klient/records") && method === "GET") return { status: 200, body: [REC] };
      if (url === "/api/objects/records/r1" && method === "DELETE") return { status: 200, body: { ok: true } };
      if (url === "/api/objects/klient") return { status: 200, body: DEF };
      return { status: 404, body: { error: { code: "test.unhandled", message: url } } };
    });
    renderApp(<ObjectRecordsPage />, "/obiekty/klient/rekordy", "/obiekty/:key/rekordy");
    await userEvent.click(await screen.findByRole("button", { name: "Usuń rekord" }));
    expect(calls.some((c) => c.init?.method === "DELETE")).toBe(false);
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Usuń" }));
    await waitFor(() =>
      expect(calls.some((c) => c.init?.method === "DELETE" && c.url === "/api/objects/records/r1")).toBe(true),
    );
  });

