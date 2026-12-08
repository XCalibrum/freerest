import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { useRef } from "react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import {
  Button,
  Card,
  ChipsSelect,
  Crumbs,
  EmptyState,
  Field,
  IconButton,
  InfoTooltip,
  Lines,
  Modal,
  PencilLink,
  Row,
  SwitchField,
  Table,
  TRow,
  TextField,
  Tile,
} from ".";

function clearOpenCookies() {
  for (const pair of document.cookie.split(";")) {
    const [name = ""] = pair.trim().split("=");
    if (name.startsWith("freerest.open.")) document.cookie = `${name}=; max-age=0; path=/`;
  }
}

describe("Crumbs", () => {
  it("pokazuje ścieżkę: poprzednie poziomy jako linki, bieżący jako tekst", () => {
    render(
      <MemoryRouter>
        <Crumbs items={[{ label: "Systemy", to: "/systemy" }, { label: "Kamienica" }]} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("navigation", { name: "Ścieżka" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Systemy" })).toHaveAttribute("href", "/systemy");
    expect(screen.getByText("Kamienica")).toHaveAttribute("aria-current", "page");
  });
});


describe("TextField", () => {
  it("zapisuje dopiero po wyjsciu z pola", async () => {
    const onCommit = vi.fn();
    render(<TextField label="Nazwa" value="start" onCommit={onCommit} />);
    const input = screen.getByRole("textbox", { name: "Nazwa" });
    await userEvent.clear(input);
    await userEvent.keyboard("nowa");
    expect(onCommit).not.toHaveBeenCalled();
    await userEvent.tab();
    expect(onCommit).toHaveBeenCalledWith("nowa");
  });

  it("edytowalne pole ma etyketę bez ołówka, a pole wyłączone ma kłódkę", () => {
    render(
      <>
        <TextField label="Nazwa" value="start" onCommit={vi.fn()} />
        <TextField label="Klucz" value="abc" disabled onCommit={vi.fn()} />
      </>,
    );
    expect(screen.getByRole("textbox", { name: "Nazwa" }).closest("label")?.querySelector("svg")).toBeNull();
    expect(
      screen.getByRole("textbox", { name: "Klucz" }).closest("label")?.querySelector("svg"),
    ).not.toBeNull();
  });
});

describe("Button", () => {
  it("klik wywoluje onClick", async () => {
    const onClick = vi.fn();
    render(
      <MemoryRouter>
        <Button onClick={onClick}>Zapisz</Button>
      </MemoryRouter>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Zapisz" }));
    expect(onClick).toHaveBeenCalled();
  });
});

describe("Modal", () => {
  it("zapis wysyla formularz okna", async () => {
    const onSubmit = vi.fn();
    render(
      <Modal title="Dodaj system" submitLabel="Dodaj" onClose={vi.fn()} onSubmit={onSubmit}>
        <Field label="Nazwa" value="" onChange={() => {}} />
      </Modal>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Dodaj" }));
    expect(onSubmit).toHaveBeenCalled();
  });

  it("wide okno jest szersze od domyślnego", () => {
    const base = render(
      <Modal title="Domyślne" onClose={vi.fn()}>
        <Field label="Nazwa" value="" onChange={() => {}} />
      </Modal>,
    );
    expect(base.container.querySelector("dialog")?.className).toContain("34rem");
    base.unmount();
    const wide = render(
      <Modal title="Szerokie" wide onClose={vi.fn()}>
        <Field label="Nazwa" value="" onChange={() => {}} />
      </Modal>,
    );
    expect(wide.container.querySelector("dialog")?.className).toContain("44rem");
  });

  it("Anuluj zamyka okno", async () => {
    const onClose = vi.fn();
    render(
      <Modal title="Dodaj system" onClose={onClose}>
        <Field label="Nazwa" value="" onChange={() => {}} />
      </Modal>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Anuluj" }));
    expect(onClose).toHaveBeenCalled();
  });
});

describe("ChipsSelect", () => {
  it("oznacza wybrana opcje i zgloszyl wybior", async () => {
    const onSelect = vi.fn();
    render(<ChipsSelect label="Typ" options={["rest", "soap"]} value="rest" onSelect={onSelect} />);
    expect(screen.getByRole("radio", { name: "rest" })).toHaveAttribute("aria-checked", "true");
    await userEvent.click(screen.getByRole("radio", { name: "soap" }));
    expect(onSelect).toHaveBeenCalledWith("soap");
  });
});

describe("Card", () => {
  beforeEach(clearOpenCookies);

  it("zapisuje stan zwinięcia sekcji do ciasteczka", async () => {
    render(
      <Card title="Sekcja" collapsible defaultOpen storageKey="test.sekcja">
        Treść
      </Card>,
    );
    const toggle = screen.getByRole("button", { name: /Sekcja/ });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Treść")).toBeVisible();
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(document.cookie).toContain("freerest.open.test.sekcja=0");
  });

  it("przywraca rozwinięcie sekcji z ciasteczka zamiast domyślnej", () => {
    document.cookie = "freerest.open.test.sekcja=1; path=/";
    render(
      <Card title="Sekcja" collapsible storageKey="test.sekcja">
        Treść
      </Card>,
    );
    expect(screen.getByRole("button", { name: /Sekcja/ })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Treść")).toBeVisible();
  });
});

describe("EmptyState", () => {
  it("pokazuje komunikat o braku pozycji", () => {
    render(<EmptyState label="Brak pozycji" />);
    expect(screen.getByText("Brak pozycji")).toBeInTheDocument();
  });
});

describe("Row", () => {
  it("klikalna treść i akcja to osobne przyciski, bez zagnieżdżenia", async () => {
    const onRow = vi.fn();
    const onAction = vi.fn();
    render(
      <ul>
        <Row
          title="Endpoint"
          onClick={onRow}
          actions={<IconButton label="Usuń" icon="trash" onClick={onAction} />}
        />
      </ul>,
    );
    const rowBtn = screen.getByRole("button", { name: /Endpoint/ });
    const actionBtn = screen.getByRole("button", { name: "Usuń" });
    expect(rowBtn.contains(actionBtn)).toBe(false);
    await userEvent.click(actionBtn);
    expect(onAction).toHaveBeenCalled();
    expect(onRow).not.toHaveBeenCalled();
    await userEvent.click(rowBtn);
    expect(onRow).toHaveBeenCalled();
  });
});

describe("Table", () => {
  it("naglowek kolumny raz na gorze; akcje w wierszu nie uruchamiaja kliku wiersza", async () => {
    const onRow = vi.fn();
    const onSwitch = vi.fn();
    const onAction = vi.fn();
    render(
      <Table head={["Pole", "Identyfikator", null]}>
        <TRow
          onClick={onRow}
          cells={[
            "Imię",
            <span key="id" onClick={(e) => e.stopPropagation()}>
              <SwitchField
                label="Identyfikator w adresie"
                checked={false}
                onChange={onSwitch}
                labelVisible={false}
              />
            </span>,
            <span key="akcje" onClick={(e) => e.stopPropagation()}>
              <IconButton label="Usuń" icon="trash" onClick={onAction} />
            </span>,
          ]}
        />
      </Table>,
    );
    expect(screen.getByRole("columnheader", { name: "Identyfikator" })).toBeInTheDocument();
    // etykieta przełącznika nie powtarza się w wierszu — jest tylko w nagłówku kolumny
    expect(screen.queryByText("Identyfikator w adresie")).not.toBeInTheDocument();
    const sw = screen.getByRole("switch", { name: "Identyfikator w adresie" });
    await userEvent.click(sw);
    expect(onSwitch).toHaveBeenCalledWith(true);
    expect(onRow).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Usuń" }));
    expect(onAction).toHaveBeenCalled();
    expect(onRow).not.toHaveBeenCalled();
    await userEvent.click(screen.getByText("Imię"));
    expect(onRow).toHaveBeenCalled();
  });
});

describe("InfoTooltip", () => {
  it("przy najechaniu na iconkę (i) pokazuje wyjaśnienie parametrów sekcji", async () => {
    render(
      <Card
        title="Konfiguracja"
        info={
          <InfoTooltip
            ariaLabel="Wyjaśnienie parametrów"
            entries={[{ term: "durable", text: "kolejka przetrwa restart brokera" }]}
          />
        }
      >
        treść
      </Card>,
    );
    const icon = screen.getByRole("button", { name: "Wyjaśnienie parametrów" });
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    await userEvent.hover(icon);
    const tip = await screen.findByRole("tooltip");
    expect(tip).toHaveTextContent("durable");
    expect(tip).toHaveTextContent("kolejka przetrwa restart brokera");
    await userEvent.unhover(icon);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });
});

describe("Ołówek przy nazwie linku do szczegółów", () => {
  it("PencilLink to link do szczegółów z ołówkiem przy nazwie", () => {
    render(
      <MemoryRouter>
        <PencilLink to="/systemy/kamienica">Kamienica</PencilLink>
      </MemoryRouter>,
    );
    const link = screen.getByRole("link", { name: "Kamienica" });
    expect(link).toHaveAttribute("href", "/systemy/kamienica");
    expect(link.querySelector("svg")).not.toBeNull();
  });

  it("Tile z adresem szczegółów ma ołówek, Tile bez adresu go nie ma", () => {
    const { unmount } = render(
      <MemoryRouter>
        <ul>
          <li>
            <Tile to="/systemy/kamienica" title="Kamienica" />
          </li>
        </ul>
      </MemoryRouter>,
    );
    expect(screen.getByRole("link", { name: "Kamienica" }).querySelector("svg")).not.toBeNull();
    unmount();
    render(
      <MemoryRouter>
        <ul>
          <li>
            <Tile onClick={() => {}} title="Folder" />
          </li>
        </ul>
      </MemoryRouter>,
    );
    expect(screen.getByRole("button", { name: "Folder" }).querySelector("svg")).toBeNull();
  });

  it("Row z adresem szczegółów jest linkiem z ołówkiem, Row z akcją go nie ma", () => {
    const { unmount } = render(
      <MemoryRouter>
        <ul>
          <li>
            <Row to="/obiekty/klient" title="Klient" />
          </li>
        </ul>
      </MemoryRouter>,
    );
    const link = screen.getByRole("link", { name: "Klient" });
    expect(link).toHaveAttribute("href", "/obiekty/klient");
    expect(link.querySelector("svg")).not.toBeNull();
    unmount();
    render(
      <MemoryRouter>
        <ul>
          <li>
            <Row onClick={() => {}} title="Element" />
          </li>
        </ul>
      </MemoryRouter>,
    );
    expect(screen.getByRole("button", { name: "Element" }).querySelector("svg")).toBeNull();
  });
});

describe("Pola z błędem walidacji", () => {
  it("Field z błędem: aria-invalid i komunikat pod polem; bez błędu nie ma", () => {
    render(
      <>
        <Field label="Imię" value="" onChange={() => {}} error="pole „Imię” jest wymagane" />
        <Field label="Nazwisko" value="" onChange={() => {}} />
      </>,
    );
    expect(screen.getByRole("textbox", { name: "Imię" })).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("pole „Imię” jest wymagane")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Nazwisko" })).not.toHaveAttribute("aria-invalid");
  });

  it("ChipsSelect i SwitchField z błędem pokazują komunikat pod polem", () => {
    render(
      <>
        <ChipsSelect label="Typ" options={["rest", "soap"]} value="" onSelect={() => {}} error="wybierz typ" />
        <SwitchField label="Aktywne" checked={false} onChange={() => {}} error="wymagane" />
      </>,
    );
    expect(screen.getByText("wybierz typ")).toBeInTheDocument();
    expect(screen.getByText("wymagane")).toBeInTheDocument();
    expect(screen.getByRole("switch", { name: "Aktywne" })).not.toBeChecked();
  });
});


const LINKS = [{ key: "a-b", source: "a", target: "b", index: 0 }];
describe("Lines", () => {
  it("przelicza linię po zmianie układu, także bez kliknięcia", async () => {
    const rect = (y: number) => () => ({ left: 0, right: 10, top: y, height: 10, width: 10 }) as DOMRect;
    function Board() {
      const box = useRef<HTMLDivElement>(null);
      return (
        <div ref={box}>
          <span data-field="source:a" />
          <span data-field="target:b" />
          <Lines container={box} links={LINKS} active={null} onHover={() => {}} />
        </div>
      );
    }
    const { container } = render(<Board />);
    const target = container.querySelector<HTMLElement>('[data-field="target:b"]')!;
    container.querySelector<HTMLElement>('[data-field="source:a"]')!.getBoundingClientRect = rect(0);
    target.getBoundingClientRect = rect(100);
    target.setAttribute("class", "x");
    await waitFor(() => expect(container.querySelector("path")?.getAttribute("d")).toMatch(/0,105$/));
    target.getBoundingClientRect = rect(40);
    target.setAttribute("class", "y");
    await waitFor(() => expect(container.querySelector("path")?.getAttribute("d")).toMatch(/0,45$/));
  });
});
