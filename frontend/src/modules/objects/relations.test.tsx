import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ObjectDetailPage, ObjectRecordsPage } from ".";
import { mockFetch, renderApp } from "../../test/utils";

const ORDER = {
  id: "o1",
  key: "order",
  name: "Zamówienie",
  description: "",
  folder: "",
  systems: [],
  publish_expand: [],
  fields: [
    { key: "number", label: "Numer", type: "text", required: false, unique: false, masked: false },
    {
      key: "client",
      label: "Klient",
      type: "reference",
      reference: "client",
      required: false,
      unique: false,
      masked: false,
    },
  ],
};
const RELS = [
  { name: "client", kind: "one", source: "order", field: "client", target: "client" },
  { name: "order-product", kind: "many", source: "order-product", field: "order", target: "order-product" },
];

const LINE = {
  ...ORDER,
  id: "op1",
  key: "order-product",
  name: "Pozycja",
  fields: [
    { key: "order", label: "Zamówienie", type: "reference", reference: "order", required: false, unique: false, masked: false },
    { key: "product", label: "Produkt", type: "reference", reference: "product", required: false, unique: false, masked: false },
    { key: "qty", label: "Ilość", type: "number", required: false, unique: false, masked: false },
  ],
};
const PRODUCT = {
  ...ORDER,
  id: "p1",
  key: "product",
  name: "Produkt",
  fields: [
    { key: "name", label: "Nazwa", type: "text", required: false, unique: false, masked: false },
    { key: "iban", label: "IBAN", type: "text", required: false, unique: false, masked: false },
  ],
};
const LINE_RELS = [
  { name: "order", kind: "one", source: "order-product", field: "order", target: "order" },
  { name: "product", kind: "one", source: "order-product", field: "product", target: "product" },
];
const PRODUCT_RELS = [
  { name: "order-product", kind: "many", source: "order-product", field: "product", target: "order-product" },
];

describe("Relacje obiektu", () => {
  it("ustawia komunikat w głąb: zamówienie → pozycje → produkt, z podglądem", async () => {
    const calls = mockFetch((url, init) => {
      if (url === "/api/objects/o1" && init?.method === "PUT") {
        const body = JSON.parse(String(init.body)) as { publish_expand: string[] };
        return { status: 200, body: { ...ORDER, publish_expand: body.publish_expand } };
      }
      if (url === "/api/objects/order") return { status: 200, body: ORDER };
      if (url === "/api/objects/order/relations") return { status: 200, body: RELS };
      if (url === "/api/objects/order-product") return { status: 200, body: LINE };
      if (url === "/api/objects/order-product/relations") return { status: 200, body: LINE_RELS };
      if (url === "/api/objects/product") return { status: 200, body: PRODUCT };
      if (url === "/api/objects/product/relations") return { status: 200, body: PRODUCT_RELS };
      return { status: 200, body: [] };
    });
    renderApp(<ObjectDetailPage />, "/obiekty/order", "/obiekty/:key");
    expect(await screen.findByText("(order-product)")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "client" })).toHaveAttribute("href", "/obiekty/client");
    expect(screen.getByText("Komunikat niesie sam rekord, bez relacji.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Ustaw zawartość komunikatu" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.click(await within(dialog).findByRole("checkbox", { name: "order-product" }));
    // zaznaczenie otwiera poziom niżej; powrót do zamówienia jest wyłączony
    expect(await within(dialog).findByText(/rekord nadrzędny/)).toBeInTheDocument();
    expect(within(dialog).queryByRole("checkbox", { name: "order-product.order" })).not.toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("checkbox", { name: "order-product.product" }));
    await waitFor(() =>
      expect(within(dialog).getByLabelText("Podgląd komunikatu").textContent).toContain('"iban": "<text>"'),
    );
    // w produkcie wsteczna relacja do pozycji nie jest powrotem (inne pole) — można wejść głębiej
    expect(await within(dialog).findByRole("checkbox", { name: "order-product.product.order-product" })).toBeInTheDocument();

    await userEvent.click(within(dialog).getByRole("button", { name: "Zapisz" }));
    await waitFor(() => {
      const put = calls.find((c) => c.init?.method === "PUT");
      expect(JSON.parse(String(put?.init?.body))).toEqual({ publish_expand: ["order-product.product"] });
    });
  });

  it("odznaczenie gałęzi zdejmuje też jej zagnieżdżenia", async () => {
    const calls = mockFetch((url, init) => {
      if (url === "/api/objects/o1" && init?.method === "PUT") return { status: 200, body: ORDER };
      if (url === "/api/objects/order") return { status: 200, body: { ...ORDER, publish_expand: ["client", "order-product.product"] } };
      if (url === "/api/objects/order/relations") return { status: 200, body: RELS };
      if (url === "/api/objects/order-product") return { status: 200, body: LINE };
      if (url === "/api/objects/order-product/relations") return { status: 200, body: LINE_RELS };
      if (url === "/api/objects/product") return { status: 200, body: PRODUCT };
      if (url === "/api/objects/product/relations") return { status: 200, body: PRODUCT_RELS };
      return { status: 200, body: [] };
    });
    renderApp(<ObjectDetailPage />, "/obiekty/order", "/obiekty/:key");
    await userEvent.click(await screen.findByRole("button", { name: "Ustaw zawartość komunikatu" }));
    const dialog = screen.getByRole("dialog");
    expect(await within(dialog).findByRole("checkbox", { name: "order-product.product" })).toBeChecked();
    await userEvent.click(within(dialog).getByRole("checkbox", { name: "order-product" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Zapisz" }));
    await waitFor(() => {
      const put = calls.find((c) => c.init?.method === "PUT");
      expect(JSON.parse(String(put?.init?.body))).toEqual({ publish_expand: ["client"] });
    });
  });

  it("w systemie relacje i komunikat są tylko do podglądu", async () => {
    mockFetch((url) => {
      if (url === "/api/objects/order") return { status: 200, body: { ...ORDER, publish_expand: ["order-product.product"] } };
      if (url === "/api/objects/order/relations") return { status: 200, body: RELS };
      return { status: 200, body: [] };
    });
    renderApp(<ObjectDetailPage />, "/systemy/sklep/obiekty/order", "/systemy/:sysSlug/obiekty/:key");
    expect(await screen.findByText("(client)")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ustaw zawartość komunikatu" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "client" })).toHaveAttribute("href", "/systemy/sklep/obiekty/client");
    expect(screen.getByText("/order/{id}?expand=order-product.product")).toBeInTheDocument();
    const summary = screen.getByRole("list", { name: "Podgląd komunikatu" });
    expect(within(summary).getByText("product")).toBeInTheDocument();
  });
});

describe("Rekordy z relacjami", () => {
  it("rozwija relacje w tabeli i edytuje referencję po id", async () => {
    const calls = mockFetch((url, init) => {
      if (url === "/api/objects/order") return { status: 200, body: ORDER };
      if (url === "/api/objects/order/relations") return { status: 200, body: RELS };
      if (url.startsWith("/api/objects/order/records") && url.includes("expand=")) {
        return {
          status: 200,
          body: [
            {
              id: "r1",
              data: {
                number: "Z/1",
                client: { id: "c1", name: "Kowalski" },
                "order-product": [{ id: "p1", qty: 2 }, { id: "p2", qty: 1 }],
              },
            },
          ],
        };
      }
      if (url.startsWith("/api/objects/order/records")) {
        return { status: 200, body: [{ id: "r1", data: { number: "Z/1", client: "c1" } }] };
      }
      if (url === "/api/objects/records/r1" && init?.method === "PATCH") return { status: 200, body: {} };
      return { status: 200, body: [] };
    });
    renderApp(<ObjectRecordsPage />, "/obiekty/order/rekordy", "/obiekty/:key/rekordy");
    expect(await screen.findByText("c1")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("checkbox", { name: "client" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "order-product" }));
    expect(await screen.findByText("Kowalski")).toBeInTheDocument();
    expect(screen.getByText("2: 2, 1")).toBeInTheDocument();
    expect(calls.some((c) => c.url.includes("expand=client%2Corder-product"))).toBe(true);

    await userEvent.click(screen.getByRole("button", { name: "Edytuj rekord" }));
    await userEvent.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => {
      const patch = calls.find((c) => c.init?.method === "PATCH");
      expect(JSON.parse(String(patch?.init?.body))).toMatchObject({ client: "c1" });
    });
  });
});

describe("Nowe pole bez nazwy", () => {
  it("referencja bez nazwy dostaje klucz obiektu docelowego, a puste pole tekstowe — komunikat w oknie", async () => {
    const calls = mockFetch((url, init) => {
      if (url === "/api/objects/o1" && init?.method === "PUT") {
        const body = JSON.parse(String(init.body)) as { fields: unknown[] };
        return { status: 200, body: { ...ORDER, fields: body.fields } };
      }
      if (url === "/api/objects/order") return { status: 200, body: { ...ORDER, fields: [] } };
      if (url.startsWith("/api/objects?q=")) return { status: 200, body: [{ ...ORDER, key: "client" }] };
      return { status: 200, body: [] };
    });
    renderApp(<ObjectDetailPage />, "/obiekty/order", "/obiekty/:key");
    await userEvent.click(await screen.findByRole("button", { name: "Dodaj pole" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Zapisz" }));
    expect(within(dialog).getByText(/Podaj nazwę pola/)).toBeInTheDocument();
    expect(calls.some((c) => c.init?.method === "PUT")).toBe(false);

    await userEvent.click(within(dialog).getByRole("radio", { name: "referencja" }));
    await userEvent.click(await within(dialog).findByRole("radio", { name: "client" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.init?.method === "PUT")).toBe(true));
    const put = calls.find((c) => c.init?.method === "PUT")!;
    const sent = JSON.parse(String(put.init?.body)) as { fields: { key: string; label: string; reference: string }[] };
    expect(sent.fields[0]).toMatchObject({ key: "client", label: "client", reference: "client" });
  });
});
