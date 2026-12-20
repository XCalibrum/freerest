import { describe, expect, it } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ConnectorPage, ConnectorsListPage, OperationPage } from ".";
import { renderApp } from "../../test/utils";
import { backend, patches } from "./fixtures.test-data";

describe("connectors", () => {
  it("lista pokazuje kafelek i tworzy łącznik w oknie", async () => {
    const calls = backend();
    renderApp(<ConnectorsListPage />, "/lacznik");
    await waitFor(() => expect(screen.getByText("CRM")).toBeInTheDocument());
    expect(screen.getByText("2 operacji · 1 połączonych")).toBeInTheDocument();
    // menu już pokazuje bieżącą pozycję — strona nie powtarza nazwy sekcji
    expect(screen.queryByRole("heading", { name: "Łącznik" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Dodaj łącznik" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Nazwa" }), "Zamówienia");
    await userEvent.click(within(dialog).getAllByRole("button", { name: "Dodaj łącznik" }).at(-1)!);
    const post = calls.find((c) => c.init?.method === "POST");
    expect(JSON.parse(String(post?.init?.body))).toMatchObject({ name: "Zamówienia" });
  });

  it("import łącznika wysyła z pliku same łączniki", async () => {
    const calls = backend();
    renderApp(<ConnectorsListPage />, "/lacznik");
    await userEvent.click(await screen.findByRole("button", { name: "Importuj łącznik" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByRole("textbox"), {
      target: { value: JSON.stringify({ system: { slug: "x" }, connectors: [{ slug: "crm" }] }) },
    });
    await userEvent.click(within(dialog).getAllByRole("button", { name: "Importuj łącznik" }).at(-1)!);
    await waitFor(() => expect(calls.some((c) => c.url === "/api/packages/import")).toBe(true));
    const post = calls.find((c) => c.url === "/api/packages/import");
    expect(JSON.parse(String(post?.init?.body))).toEqual({ connectors: [{ slug: "crm" }] });
  });

  it("tablica: dwie strony, połączenie klik-klik i przeciągnięciem, nowa usługa, poświadczenie", async () => {
    const calls = backend();
    renderApp(<ConnectorPage />, "/lacznik/crm", "/lacznik/:slug");
    await waitFor(() => expect(screen.getByRole("heading", { name: "CRM" })).toBeInTheDocument());
    expect(screen.getByRole("heading", { name: "Wystawiasz" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Systemy docelowe" })).toBeInTheDocument();
    expect(screen.getByText("niepołączona")).toBeInTheDocument();
    expect(screen.getByText(/„Pobranie klienta” nie jest połączona/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Połącz Pobranie klienta" }));
    await userEvent.click(screen.getByRole("button", { name: "Połącz z GET /customers/{id}" }));
    await waitFor(() => expect(patches(calls).at(-1)?.routes).toHaveLength(2));
    expect(patches(calls).at(-1)?.routes).toContainEqual({ exposed_op: "ex2", target_op: "tg2", request_mapping: [], response_mapping: [], errors: [] });

    // przeciągnięcie na inną operację zmienia cel połączenia
    fireEvent.dragStart(screen.getByRole("button", { name: "Połącz Utworzenie klienta" }));
    const row = screen.getByRole("link", { name: "GET /customers/{id}" }).closest("li")!;
    fireEvent.dragOver(row);
    expect(row).toHaveAttribute("data-over", "true");
    fireEvent.drop(screen.getByRole("link", { name: "GET /customers/{id}" }).closest("li")!);
    await waitFor(() =>
      expect(patches(calls).at(-1)?.routes).toContainEqual(expect.objectContaining({ exposed_op: "ex1", target_op: "tg2" })),
    );

    await userEvent.click(screen.getAllByRole("button", { name: "Dodaj usługę SOAP" })[0]!);
    await waitFor(() =>
      expect(patches(calls).at(-1)).toMatchObject({ exposed: { services: [expect.anything(), expect.objectContaining({ kind: "soap" })] } }),
    );
    // edycja systemu w oknie: poświadczenie zapisuje się razem po „Zapisz”
    await userEvent.click(screen.getByRole("button", { name: "Edytuj system: Bank główny" }));
    const systemDialog = await screen.findByRole("dialog");
    await userEvent.click(within(systemDialog).getByRole("button", { name: "Wybierz poświadczenie: bez poświadczenia" }));
    const picker = (await screen.findAllByRole("dialog")).at(-1)!;
    await userEvent.type(within(picker).getByRole("searchbox"), "bank");
    await userEvent.click(await within(picker).findByRole("button", { name: /Bank API/ }));
    await userEvent.click(within(systemDialog).getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(patches(calls).at(-1)).toMatchObject({ target: { systems: [{ id: "sys1", credential_id: "k1" }] } }));

    // zwijanie systemu: chevron chowa treść, stan zapamiętuje ciasteczko
    const card = document.getElementById("target-system-sys1")!;
    const toggle = screen.getByRole("button", { name: /^Bank główny/ });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    // otwarty: w nagłówku nie ma kotwic — linie łączenia celują w prawdziwe wiersze w ciele
    expect(card.querySelector("header [data-field]")).toBeNull();
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(document.cookie).toContain("freerest.open.target-system-sys1=0");
    // zwinięty: 1-pikselowe kotwice (`target:<opId>`) w podtytule podtrzymują linie łączenia —
    // bez nich wiersze mają zero szerokości i `Lines` gubi linie do zwiniętej karty
    expect(card.querySelectorAll("header [data-field^='target:']")).toHaveLength(2);
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(card.querySelector("header [data-field]")).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Dodaj system docelowy" }));
    await waitFor(() => expect((patches(calls).at(-1)?.target as { systems: unknown[] }).systems).toHaveLength(2));
  });

  it("operacja: przykład żądania, nowy błąd i adres", async () => {
    const calls = backend();
    renderApp(<OperationPage />, "/lacznik/crm/operacja/ex1", "/lacznik/:slug/operacja/:opId");
    await waitFor(() => expect(screen.getByRole("heading", { name: "Utworzenie klienta" })).toBeInTheDocument());
    expect(await screen.findByText("http://pc:8300/connect/crm/klient/customers")).toBeInTheDocument();
    const example = screen.getByRole("textbox", { name: "Przykład odpowiedzi (JSON)" });
    await userEvent.click(example);
    await userEvent.paste('{"Id": "7"}');
    await userEvent.tab();
    await waitFor(() =>
      expect(patches(calls).at(-1)).toMatchObject({ exposed: { services: [{ operations: [expect.objectContaining({ response: { Id: "7" } }), expect.anything()] }] } }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Dodaj błąd" }));
    await waitFor(() => {
      const ops = (patches(calls).at(-1)?.exposed as { services: { operations: { errors: unknown[] }[] }[] }).services[0]!.operations;
      expect(ops[0]!.errors).toHaveLength(2);
    });
  });

  it("operacja: sekcje Operacja, Przykłady i błędy są zwijane, stan zapamiętuje ciasteczko", async () => {
    backend();
    renderApp(<OperationPage />, "/lacznik/crm/operacja/ex1", "/lacznik/:slug/operacja/:opId");
    await waitFor(() => expect(screen.getByRole("heading", { name: "Utworzenie klienta" })).toBeInTheDocument());
    const toggles = [
      screen.getByRole("button", { name: "Operacja" }),
      screen.getByRole("button", { name: "Przykłady" }),
      screen.getByRole("button", { name: /^Błędy, które dostaje A/ }),
    ];
    expect(toggles.every((toggle) => toggle.getAttribute("aria-expanded") === "true")).toBe(true);
    for (const toggle of toggles) await userEvent.click(toggle);
    expect(toggles.every((toggle) => toggle.getAttribute("aria-expanded") === "false")).toBe(true);
    expect(document.cookie).toContain("freerest.open.conn.op.ex1.operation=0");
    expect(document.cookie).toContain("freerest.open.conn.op.ex1.examples=0");
    expect(document.cookie).toContain("freerest.open.conn.op.ex1.errors=0");
    // zwinięta sekcja chowa treść z drzewa dostępności
    expect(screen.queryByRole("textbox", { name: "Przykład odpowiedzi (JSON)" })).not.toBeInTheDocument();
    for (const toggle of toggles) await userEvent.click(toggle);
    expect(toggles.every((toggle) => toggle.getAttribute("aria-expanded") === "true")).toBe(true);
    expect(screen.getByRole("textbox", { name: "Przykład odpowiedzi (JSON)" })).toBeInTheDocument();
  });

  it("safer: ustawienia zapisują się, wpisy mają stan, ponowienie i usunięcie", async () => {
    const calls = backend();
    renderApp(<ConnectorPage />, "/lacznik/crm", "/lacznik/:slug");
    await screen.findByText("k-1");
    expect(screen.getByText("wymaga uwagi")).toBeInTheDocument();
    expect(screen.getByText("czeka")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("switch", { name: "Odkładaj niedostarczone komunikaty" }));
    await waitFor(() => expect(patches(calls).at(-1)?.safer).toEqual({ enabled: true, retry_interval_s: 60, max_attempts: 5 }));
    await userEvent.click(screen.getAllByRole("button", { name: "Ponów teraz" })[0]);
    await waitFor(() => expect(calls.some((c) => c.url === "/api/connectors/crm/safer/s1/retry")).toBe(true));
    await userEvent.click(screen.getAllByRole("button", { name: "Usuń" })[0]);
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: /Usuń|Potwierdź|OK/ }));
    await waitFor(() => expect(calls.some((c) => c.init?.method === "DELETE" && c.url === "/api/connectors/crm/safer/s1")).toBe(true));
  });
});
