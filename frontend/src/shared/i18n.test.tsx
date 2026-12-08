import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { getLang, missingEnglish, setLang, t } from "./i18n";
import { mockFetch, renderApp } from "../test/utils";

describe("i18n", () => {
  it("każdy tekst polski ma tłumaczenie angielskie", () => {
    expect(missingEnglish()).toEqual([]);
  });

  it("przełącznik w Ustawieniach zmienia język interfejsu i go pamięta", async () => {
    setLang("pl");
    mockFetch(() => ({ status: 200, body: [] }));
    renderApp(<App />, "/ustawienia");
    await userEvent.click(await screen.findByRole("radio", { name: "English" }));
    expect(getLang()).toBe("en");
    expect(localStorage.getItem("freerest.lang")).toBe("en");
    expect(await screen.findByRole("heading", { name: "Settings" })).toBeInTheDocument();
    expect(t("nav.systems")).toBe("Systems");
    await userEvent.click(screen.getByRole("radio", { name: "Polski" }));
    expect(await screen.findByRole("heading", { name: "Ustawienia" })).toBeInTheDocument();
  });
});
