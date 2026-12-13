import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import { Markdown } from "./markdown";
import { renderApp } from "../../test/utils";

describe("Markdown", () => {
  it("rozpoznaje listy, tabelę, kod i wyróżnienia", () => {
    const { container } = renderApp(
      <Markdown
        text={"## Wynik\n**Dwa** pola:\n- imię\n  - zagnieżdżone\n- `pesel`\n\n| Pole | Typ |\n|---|---|\n| a | tekst |\n\n```json\n{\"a\": 1}\n```\n1. raz\n2. dwa"}
      />,
    );
    expect(container.querySelectorAll("ul")).toHaveLength(2);
    expect(container.querySelectorAll("ol > li")).toHaveLength(2);
    expect(screen.getByRole("cell", { name: "tekst" })).toBeInTheDocument();
    expect(container.querySelector("pre")).toHaveTextContent('{"a": 1}');
    expect(container.querySelector("strong")).toHaveTextContent("Dwa");
  });

  it("odnośniki: ekran aplikacji, obca strona i groźny schemat", () => {
    renderApp(
      <Markdown text={"[Klient](/obiekty/klient) [strona](https://x.test) [zły](javascript:alert) <img src=x>"} />,
    );
    expect(screen.getByRole("link", { name: "Klient" })).toHaveAttribute("href", "/obiekty/klient");
    expect(screen.getByRole("link", { name: "strona" })).toHaveAttribute("target", "_blank");
    expect(screen.queryByRole("link", { name: "zły" })).toBeNull();
    expect(document.querySelector("img")).toBeNull();
  });

  it("niedomknięty kod w trakcie pisania nie psuje widoku", () => {
    const { container } = renderApp(<Markdown text={"Tak:\n```\nGET /x"} />);
    expect(container.querySelector("pre")).toHaveTextContent("GET /x");
  });
});
