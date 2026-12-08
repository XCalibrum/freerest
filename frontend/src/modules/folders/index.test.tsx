import { describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { FolderPicker, FolderParentTile, FolderTile, type Folder } from ".";
import { TileGrid } from "../design_system";
import { mockFetch, renderApp } from "../../test/utils";

const FOLDER: Folder = {
  id: "f1",
  kind: "system",
  slug: "platnosci",
  parent: "",
  name: "Płatności",
  description: "",
  color: "green",
};

describe("FolderTile", () => {
  it("ma kolor foldera jako tło całego kafelka, a próbki koloru ten sam odcień", async () => {
    mockFetch(() => ({ status: 200, body: FOLDER }));
    renderApp(
      <TileGrid>
        <FolderTile
          folder={FOLDER}
          count={1}
          onOpen={() => {}}
          onDropItem={() => {}}
          onChanged={() => {}}
          onError={() => {}}
        />
      </TileGrid>,
    );
    const card = screen.getByText("Płatności").closest("li")!.firstElementChild!;
    expect(card.className).toContain("bg-fill-green");
    expect(card.className).not.toContain("bg-surface");
    await userEvent.click(screen.getByRole("button", { name: "Zmień folder: Płatności" }));
    const swatch = screen.getByRole("radio", { name: "green" });
    expect(swatch).toHaveAttribute("aria-checked", "true");
    expect(swatch.className).toContain("bg-fill-green");
    expect(screen.getByRole("radio", { name: "rose" }).className).toContain("bg-fill-rose");
  });

  it("otwiera się kliknięciem i przyjmuje upuszczenie elementu", async () => {
    const onOpen = vi.fn();
    const onDropItem = vi.fn();
    renderApp(
      <TileGrid>
        <FolderTile
          folder={FOLDER}
          count={2}
          onOpen={onOpen}
          onDropItem={onDropItem}
          onChanged={() => {}}
          onError={() => {}}
        />
      </TileGrid>,
    );
    expect(screen.getByText("Płatności")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Płatności 2/ }));
    expect(onOpen).toHaveBeenCalled();
    const li = screen.getByText("Płatności").closest("li")!;
    fireEvent.drop(li);
    expect(onDropItem).toHaveBeenCalled();
  });

  it("zmienia nazwę przez okno i zapisuje", async () => {
    const calls = mockFetch(() => ({ status: 200, body: { ...FOLDER, name: "Banki" } }));
    const onChanged = vi.fn();
    renderApp(
      <TileGrid>
        <FolderTile
          folder={FOLDER}
          count={0}
          onOpen={() => {}}
          onDropItem={() => {}}
          onChanged={onChanged}
          onError={() => {}}
        />
      </TileGrid>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Zmień folder: Płatności" }));
    const input = screen.getByRole("textbox", { name: "Nazwa foldera" });
    await userEvent.clear(input);
    await userEvent.keyboard("Banki");
    await userEvent.click(screen.getByRole("button", { name: "Zapisz" }));
    const put = calls.find((c) => c.init?.method === "PUT");
    expect(put?.url).toBe("/api/folders/f1");
    expect(JSON.parse(String(put?.init?.body))).toEqual({ name: "Banki", color: "green" });
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
  });

  it("usuwa folder dopiero po potwierdzeniu", async () => {
    const calls = mockFetch(() => ({ status: 200, body: { ok: true } }));
    renderApp(
      <TileGrid>
        <FolderTile
          folder={FOLDER}
          count={0}
          onOpen={() => {}}
          onDropItem={() => {}}
          onChanged={() => {}}
          onError={() => {}}
        />
      </TileGrid>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Usuń folder: Płatności" }));
    await userEvent.click(screen.getByRole("button", { name: "Usuń" }));
    await waitFor(() =>
      expect(calls.some((c) => c.init?.method === "DELETE" && c.url === "/api/folders/f1")).toBe(
        true,
      ),
    );
  });
});

describe("FolderParentTile", () => {
  it("klik prowadzi wyżej, upuszczenie przenosi wyżej", async () => {
    const onUp = vi.fn();
    const onDropItem = vi.fn();
    renderApp(
      <TileGrid>
        <FolderParentTile label="Wszystkie" onUp={onUp} onDropItem={onDropItem} />
      </TileGrid>,
    );
    await userEvent.click(screen.getByRole("button", { name: /Wszystkie/ }));
    expect(onUp).toHaveBeenCalled();
    fireEvent.drop(screen.getByText("Wszystkie").closest("li")!);
    expect(onDropItem).toHaveBeenCalled();
  });
});

describe("FolderPicker", () => {
  it("wybór foldera ścieżką i powrót do braku folderu", async () => {
    const child: Folder = { ...FOLDER, id: "f2", slug: "oddzial", name: "Oddział", parent: "platnosci" };
    const onChange = vi.fn();
    renderApp(<FolderPicker folders={[FOLDER, child]} value="" onChange={onChange} />);
    await userEvent.click(screen.getByRole("radio", { name: "Płatności" }));
    expect(onChange).toHaveBeenCalledWith("platnosci");
    await userEvent.click(screen.getByRole("radio", { name: "Płatności / Oddział" }));
    expect(onChange).toHaveBeenLastCalledWith("oddzial");
    await userEvent.click(screen.getByRole("radio", { name: "Bez folderu" }));
    expect(onChange).toHaveBeenLastCalledWith("");
  });
});
