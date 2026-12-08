/** Linie SVG łączące elementy `[data-field="source:..."]` z `[data-field="target:..."]` w kontenerze, przeliczane przy przewijaniu i po każdej zmianie układu. */

import { RefObject, useEffect, useLayoutEffect, useState } from "react";

export type Link = { key: string; source: string; target: string; index: number };
type Points = { x1: number; y1: number; x2: number; y2: number };
type Drawn = Link & Points;

function curve(d: Points): string {
  const mid = (d.x1 + d.x2) / 2;
  return `M${d.x1},${d.y1} C${mid},${d.y1} ${mid},${d.y2} ${d.x2},${d.y2}`;
}

function find(container: HTMLElement, side: string, path: string): HTMLElement | null {
  const candidates = container.querySelectorAll<HTMLElement>(`[data-field="${side}:${CSS.escape ? CSS.escape(path) : path}"]`);
  // Ten sam klucz może mieć kilka kopii (np. zwinięta karta chowa wiersze w ciele,
  // a kotwice zostawia w nagłówku): linia musi celować w PIERWSZY WIDOCZNY kandydat,
  // nigdy w ukryty (display:none => rozmiar 0), żeby nie „leciał w kosmos”.
  for (const el of candidates) {
    if (el.getBoundingClientRect().width > 0) return el;
  }
  return candidates.length ? candidates[0] : null;
}

export function Lines(props: {
  container: RefObject<HTMLDivElement>;
  links: Link[];
  active: number | null;
  onHover: (index: number | null) => void;
  onClick?: (index: number) => void;
  /** od jakiej szerokości widać linie (kolumny obok siebie); domyślnie `lg` */
  from?: "md" | "lg";
  /** źródło łączenia w toku: od niego biegnie linia za kursorem (przeciąganie albo klik-klik) */
  pending?: string | null;
}) {
  const [tick, setTick] = useState(0);
  const [drawn, setDrawn] = useState<Drawn[]>([]);
  const [ghost, setGhost] = useState<Points | null>(null);
  const { pending, container } = props;
  useEffect(() => {
    setGhost(null);
    if (!pending) return;
    const move = (e: MouseEvent) => {
      const el = container.current;
      const source = el && find(el, "source", pending);
      if (!el || !source) return;
      const box = el.getBoundingClientRect();
      const a = source.getBoundingClientRect();
      // nad celem linia przyczepia się do jego krawędzi
      const over = e.target instanceof Element ? e.target.closest('[data-field^="target:"]') : null;
      const b = over?.getBoundingClientRect();
      setGhost({
        x1: a.right - box.left,
        y1: a.top + a.height / 2 - box.top,
        x2: b ? b.left - box.left : e.clientX - box.left,
        y2: b ? b.top + b.height / 2 - box.top : e.clientY - box.top,
      });
    };
    document.addEventListener("mousemove", move);
    document.addEventListener("dragover", move);
    return () => {
      document.removeEventListener("mousemove", move);
      document.removeEventListener("dragover", move);
    };
  }, [pending, container]);
  useEffect(() => {
    const bump = () => setTick((n) => n + 1);
    const el = props.container.current;
    el?.addEventListener("scroll", bump, true);
    window.addEventListener("resize", bump);
    // Zmiany układu (zwijanie kart, nowe wiersze, dane dociągnięte później) łapiemy PO fakcie:
    // nasłuch kliknięcia potrafił mierzyć DOM sprzed przerysowania i linie wskazywały puste miejsce.
    // Zmiany we własnym SVG pomijamy, inaczej przeliczanie zapętliłoby się.
    const mutations = new MutationObserver((records) => {
      if (records.some((r) => !(r.target instanceof Element && r.target.closest("svg")))) bump();
    });
    const resizes = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(bump);
    if (el) {
      mutations.observe(el, { subtree: true, childList: true, attributes: true, characterData: true });
      resizes?.observe(el);
    }
    return () => {
      el?.removeEventListener("scroll", bump, true);
      window.removeEventListener("resize", bump);
      mutations.disconnect();
      resizes?.disconnect();
    };
  }, [props.container]);
  useLayoutEffect(() => {
    const el = props.container.current;
    if (!el) return;
    const box = el.getBoundingClientRect();
    const out: Drawn[] = [];
    for (const link of props.links) {
      const s = find(el, "source", link.source);
      const t = find(el, "target", link.target);
      if (!s || !t) continue;
      const a = s.getBoundingClientRect();
      const b = t.getBoundingClientRect();
      if (!a.width || !b.width) continue;
      out.push({ ...link, x1: a.right - box.left, y1: a.top + a.height / 2 - box.top, x2: b.left - box.left, y2: b.top + b.height / 2 - box.top });
    }
    setDrawn(out);
  }, [props.links, props.container, tick]);
  // układ kolumn zmienia się po wczytaniu danych (wysokość wierszy): przelicz po klatce
  useEffect(() => {
    const id = requestAnimationFrame(() => setTick((n) => n + 1));
    return () => cancelAnimationFrame(id);
  }, [props.links]);
  return (
    <svg className={`pointer-events-none absolute inset-0 hidden h-full w-full ${props.from === "md" ? "md:block" : "lg:block"}`} aria-hidden="true">
      {drawn.map((d) => {
        const on = props.active === d.index;
        return (
          <path
            key={d.key}
            d={curve(d)}
            fill="none"
            stroke="rgb(var(--c-accent))"
            strokeOpacity={on ? 1 : 0.45}
            strokeWidth={on ? 2.5 : 1.5}
            className="pointer-events-auto cursor-pointer"
            onMouseEnter={() => props.onHover(d.index)}
            onMouseLeave={() => props.onHover(null)}
            onClick={() => props.onClick?.(d.index)}
          />
        );
      })}
      {ghost && <path data-testid="pending-line" d={curve(ghost)} fill="none" stroke="rgb(var(--c-accent))" strokeWidth={2} strokeDasharray="6 4" />}
    </svg>
  );
}
