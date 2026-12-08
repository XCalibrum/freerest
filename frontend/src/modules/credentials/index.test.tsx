import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { CredentialsPage } from ".";
import { ConnectorsListPage } from "../connectors";
import { mockFetch, renderApp } from "../../test/utils";

type Cred = { id: string; name: string; kind: string; meta: Record<string, string>; has_secret: boolean; used_by: string[] };

function backend(initial: Cred[] = []) {
  const store: Cred[] = [...initial];
  const calls = mockFetch((url, init) => {
    const method = init?.method ?? "GET";
    if (url === "/api/credentials/kinds") return { status: 200, body: [] };
    if (url === "/api/credentials" && method === "GET") return { status: 200, body: store };
    if (url === "/api/credentials" && method === "POST") {
      const body = JSON.parse(String(init?.body));
      const cred = { id: "c1", name: body.name, kind: body.kind, meta: body.meta, has_secret: true, used_by: [] };
      store.push(cred);
      return { status: 201, body: cred };
    }
    if (method === "DELETE")
      return {
        status: 409,
        body: {
          error: {
            code: "credentials.in_use",
            message: "To poświadczenie jest używane: łącznik crm-klient.",
            issues: ["łącznik crm-klient"],
          },
        },
      };
    return { status: 404, body: {} };
  });
  return calls;
}

describe("CredentialsPage", () => {
  it("dodaje poświadczenie bearer, a sekret nie pojawia się na liście", async () => {
    const calls = backend();
    renderApp(<CredentialsPage />, "/lacznik/poswiadczenia");
    await userEvent.click(screen.getByRole("button", { name: "Dodaj poświadczenie" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Nazwa" }), "Bank API");
    expect(within(dialog).getByRole("radio", { name: "Token Bearer" })).toHaveAttribute("aria-checked", "true");
    const token = within(dialog).getByLabelText("Token");
    expect(token).toHaveAttribute("type", "password");
    await userEvent.type(token, "tajny-token-XYZ");
    await userEvent.click(within(dialog).getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(screen.getByText("Bank API")).toBeInTheDocument());
    const post = calls.find((c) => c.init?.method === "POST");
    expect(JSON.parse(String(post?.init?.body))).toMatchObject({
      name: "Bank API",
      kind: "bearer",
      secret: { token: "tajny-token-XYZ" },
    });
    expect(screen.queryByText(/tajny-token-XYZ/)).not.toBeInTheDocument();
    expect(screen.getByText(/sekret zapisany, niewidoczny/)).toBeInTheDocument();
  });

  it("pokazuje błąd 409 przy usuwaniu używanego poświadczenia", async () => {
    backend([{ id: "c9", name: "CRM", kind: "basic", meta: {}, has_secret: true, used_by: ["łącznik crm-klient"] }]);
    renderApp(<CredentialsPage />, "/lacznik/poswiadczenia");
    await waitFor(() => expect(screen.getByText("CRM")).toBeInTheDocument());
    expect(screen.getByText(/Użyte przez: łącznik crm-klient/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Usuń poświadczenie: CRM" }));
    await userEvent.click(screen.getByRole("button", { name: "Usuń" }));
    await waitFor(() =>
      expect(screen.getByText(/To poświadczenie jest używane: łącznik crm-klient/)).toBeInTheDocument(),
    );
  });

  it("zakładki przełączają Łączniki i Poświadczenia", async () => {
    backend();
    renderApp(<ConnectorsListPage />, "/lacznik");
    const tabs = screen.getByRole("navigation", { name: "Sekcje łącznika" });
    expect(within(tabs).getByRole("link", { name: "Poświadczenia" })).toHaveAttribute("href", "/lacznik/poswiadczenia");
    expect(screen.getByText(/Brak łączników/)).toBeInTheDocument();
  });
});
