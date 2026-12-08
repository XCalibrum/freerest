/** Pomocniki testów frontendu. */

import { ReactNode } from "react";
import { render } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

/** Renderuje ekran tak, jakby był podpięty pod trasę o tym adresie (pattern z parametrami). */
export function renderApp(ui: ReactNode, route = "/", pattern = "*") {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <Routes>
        <Route path={pattern} element={ui} />
      </Routes>
    </MemoryRouter>,
  );
}

/** Atrapa fetch: zwraca zaprogramowaną odpowiedź JSON. */
export function mockFetch(handler: (url: string, init?: RequestInit) => { status: number; body: unknown }) {
  const calls: { url: string; init?: RequestInit }[] = [];
  const fn = async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    const res = handler(url, init);
    return new Response(
      typeof res.body === "string" ? res.body : JSON.stringify(res.body),
      { status: res.status, headers: { "Content-Type": "application/json" } },
    );
  };
  vi.stubGlobal("fetch", fn);
  return calls;
}
