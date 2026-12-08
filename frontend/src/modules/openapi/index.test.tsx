import { describe, expect, it } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { OpenApiImportPage } from ".";
import { mockFetch, renderApp } from "../../test/utils";

describe("OpenApiImportPage", () => {
  it("pokazuje podgląd paczki z definicji", async () => {
    mockFetch(() => ({ status: 200, body: { system: { slug: "faktury" } } }));
    renderApp(<OpenApiImportPage />, "/import");
    fireEvent.click(screen.getByRole("button", { name: "Podgląd" }));
    await waitFor(() => expect(screen.getByText(/"faktury"/)).toBeInTheDocument());
    expect(
      screen.getByText(/OpenAPI 3\.x \/ Swagger 2\.0.*WSDL 1\.1.*AsyncAPI/),
    ).toBeInTheDocument();
  });
});
