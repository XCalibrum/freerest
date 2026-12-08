/** Zawartość komunikatu tematów i kolejek par (`publish_expand`) jako drzewo relacji w głąb:
 * po lewej relacje rozwijane poziom po poziomie (zaznaczenie głębszej włącza też drogę do niej,
 * odznaczenie zdejmuje całą gałąź), po prawej szkielet komunikatu liczony z definicji pól.
 * Relacja wracająca do rekordu nadrzędnego (np. `order-product → order` pod `order`) jest
 * pokazana, ale wyłączona — byłaby pętlą, a ten rekord i tak już jest wyżej w komunikacie. */

import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import { Badge, Icon, Modal } from "../design_system";
import type { ObjectDef } from ".";
import type { Relation } from "./relations";

registerMessages({
  "msg.title": "Zawartość komunikatu: {name}",
  "msg.treeHint":
    "Zaznacz relacje, które mają jechać razem z rekordem. Rozwiń strzałką, żeby wejść poziom głębiej (najwyżej {max}).",
  "msg.preview": "Podgląd komunikatu",
  "msg.previewHint": "Szkielet z definicji pól; listy pokazują jeden element (w komunikacie najwyżej 100 na poziom).",
  "msg.open": "Rozwiń: {name}",
  "msg.close": "Zwiń: {name}",
  "msg.back": "rekord nadrzędny — już jest wyżej w komunikacie",
  "msg.deepest": "najgłębszy poziom",
  "msg.noRels": "brak dalszych relacji",
  "msg.loading": "Wczytywanie…",
  "msg.fanout": "lista w liście",
  "msg.fanoutHint": "Listy zagnieżdżone w listach szybko puchną — każda pozycja niesie własną listę.",
  "msg.selected": "Zaznaczone ścieżki: {n}",
  "msg.apiName": "Nazwa w API (ścieżka expand)",
});

/** Najgłębsza ścieżka `expand` — ta sama stała co `MAX_DEPTH` w backendzie (`objects/relations.py`). */
export const MAX_DEPTH = 5;

const fill = (text: string, vars: Record<string, string | number>) =>
  text.replace(/\{(\w+)\}/g, (m, k: string) => String(vars[k] ?? m));

/** Ścieżki-liście (`a.b.c`) → wszystkie węzły na drodze (`a`, `a.b`, `a.b.c`). */
export function nodesOf(leaves: string[]): Set<string> {
  const out = new Set<string>();
  for (const leaf of leaves) {
    const segs = leaf.split(".").filter(Boolean);
    segs.forEach((_, i) => out.add(segs.slice(0, i + 1).join(".")));
  }
  return out;
}

/** Węzły → same liście w kolejności zaznaczania (tyle wysyła `publish_expand`). */
export function leavesOf(nodes: Set<string>): string[] {
  const all = [...nodes];
  return all.filter((p) => !all.some((o) => o.startsWith(`${p}.`)));
}

/** Powrót do rekordu nadrzędnego: weszliśmy listą (`order → order-product`) i ta sama referencja
 * prowadzi z powrotem (`order-product.order`) — zawsze ten sam rekord, czysta pętla. Odwrotnie
 * (`order-product.product → order-product`) to nie pętla: lista ma też inne pozycje tego produktu. */
const isBack = (rel: Relation, via?: Relation) =>
  !!via && via.kind === "many" && rel.kind === "one" && rel.source === via.source && rel.field === via.field;

type Graph = {
  rels: Record<string, Relation[] | undefined>;
  defs: Record<string, ObjectDef | undefined>;
  ensure: (key: string) => void;
};

/** Relacje i definicje obiektów wczytywane leniwie, raz na obiekt. */
function useGraph(root: ObjectDef): Graph {
  const [rels, setRels] = useState<Record<string, Relation[] | undefined>>({});
  const [defs, setDefs] = useState<Record<string, ObjectDef | undefined>>({ [root.key]: root });
  const asked = useRef(new Set<string>());
  const ensure = (key: string) => {
    if (asked.current.has(key)) return;
    asked.current.add(key);
    void api<Relation[]>(`/api/objects/${key}/relations`)
      .then((rows) => setRels((r) => ({ ...r, [key]: Array.isArray(rows) ? rows : [] })))
      .catch(() => setRels((r) => ({ ...r, [key]: [] })));
    if (key !== root.key) {
      void api<ObjectDef>(`/api/objects/${key}`)
        .then((d) => Array.isArray(d?.fields) && setDefs((m) => ({ ...m, [key]: d })))
        .catch(() => undefined);
    }
  };
  return { rels, defs, ensure };
}

type Json = string | number | boolean | null | Json[] | { [k: string]: Json };

/** Szkielet rekordu obiektu z rozwiniętymi relacjami zaznaczonymi pod `prefix`. */
function skeleton(g: Graph, key: string, nodes: Set<string>, prefix: string, via?: Relation): Json {
  const def = g.defs[key];
  const rels = g.rels[key];
  if (!def || !rels) return "…";
  const chosen = (r: Relation) => !isBack(r, via) && nodes.has(prefix + r.name);
  const sub = (r: Relation) => skeleton(g, r.target, nodes, `${prefix}${r.name}.`, r);
  // obiekt z identyfikatorem (`id_field`) jedzie bez wewnętrznego id, a referencje do niego to jego wartość
  const hasIdent = !!def.id_field && def.fields.some((f) => f.key === def.id_field);
  const out: Record<string, Json> = hasIdent ? {} : { id: "<id>" };
  for (const f of def.fields) {
    const fwd = rels.find((r) => r.kind === "one" && r.field === f.key && chosen(r));
    const refKey = f.type === "reference" ? g.defs[f.reference ?? ""]?.id_field : "";
    if (fwd) out[f.key] = sub(fwd);
    else if (f.type === "reference") out[f.key] = refKey ? `<${refKey} ${f.reference}>` : `<id ${f.reference ?? ""}>`.replace(" >", ">");
    else out[f.key] = `<${f.type}>`;
  }
  for (const r of rels) if (r.kind === "many" && chosen(r)) out[r.name] = [sub(r)];
  return out;
}

/** Nazwa relacji dla człowieka: do przodu — etykieta pola referencji, wstecz — nazwa obiektu,
 * który wskazuje (z etykietą pola, gdy wskazuje kilkoma polami albo ma własną nazwę relacji). */
function relationLabel(g: Graph, r: Relation): string {
  const src = g.defs[r.source];
  const field = src?.fields.find((f) => f.key === r.field);
  const fieldLabel = field?.label || r.field;
  if (r.kind === "one") return fieldLabel;
  const name = src?.name || r.source;
  return r.name === r.source ? name : `${name} (${fieldLabel})`;
}

function Branch(props: {
  g: Graph;
  objKey: string;
  prefix: string;
  depth: number;
  via?: Relation;
  manyAbove: number;
  nodes: Set<string>;
  open: Set<string>;
  onCheck: (path: string, on: boolean, target: string) => void;
  onOpen: (path: string, on: boolean, target: string) => void;
}) {
  const rels = props.g.rels[props.objKey];
  // definicje obiektów docelowych: ich nazwy i etykiety pól zamiast kluczy API
  useEffect(() => {
    for (const r of rels ?? []) props.g.ensure(r.target);
  });
  if (!rels) return <li className="py-1 pl-6 text-xs text-muted">{t("msg.loading")}</li>;
  if (rels.length === 0) return <li className="py-1 pl-6 text-xs text-muted">{t("msg.noRels")}</li>;
  return (
    <>
      {rels.map((r) => {
        const path = props.prefix + r.name;
        if (isBack(r, props.via)) {
          return (
            <li key={path} className="flex items-center gap-1.5 py-1 pl-6 text-xs text-muted">
              <span className="line-through decoration-line">{relationLabel(props.g, r)}</span>
              <span>— {t("msg.back")}</span>
            </li>
          );
        }
        const checked = props.nodes.has(path);
        const isOpen = props.open.has(path);
        const canGoDeeper = props.depth < MAX_DEPTH;
        const fanout = r.kind === "many" && props.manyAbove > 0;
        return (
          <li key={path}>
            <div className="flex items-center gap-1.5 py-1">
              {canGoDeeper ? (
                <button
                  type="button"
                  className="grid h-5 w-5 place-items-center rounded text-muted hover:bg-raised"
                  aria-label={fill(t(isOpen ? "msg.close" : "msg.open"), { name: path })}
                  aria-expanded={isOpen}
                  onClick={() => props.onOpen(path, !isOpen, r.target)}
                >
                  <Icon name="chevron" className={`h-3.5 w-3.5 transition-transform ${isOpen ? "rotate-90" : ""}`} />
                </button>
              ) : (
                <span className="w-5" title={t("msg.deepest")} />
              )}
              <label className="flex min-w-0 cursor-pointer items-center gap-1.5">
                <input
                  type="checkbox"
                  aria-label={path}
                  checked={checked}
                  onChange={(e) => props.onCheck(path, e.target.checked, r.target)}
                />
                <span className={checked ? "font-medium" : ""}>{relationLabel(props.g, r)}</span>
              </label>
              <code className="text-[11px] text-muted" title={t("msg.apiName")}>{r.name}</code>
              <Badge tone={r.kind === "one" ? "blue" : "violet"}>{r.kind === "one" ? t("rel.one") : t("rel.many")}</Badge>
              <span className="truncate text-[11px] text-muted">→ {props.g.defs[r.target]?.name || r.target}</span>
              {fanout && checked && (
                <span className="text-[11px] text-tint-amber" title={t("msg.fanoutHint")}>
                  {t("msg.fanout")}
                </span>
              )}
            </div>
            {isOpen && canGoDeeper && (
              <ul className="ml-2.5 border-l border-line pl-2">
                <Branch
                  {...props}
                  objKey={r.target}
                  prefix={`${path}.`}
                  depth={props.depth + 1}
                  via={r}
                  manyAbove={props.manyAbove + (r.kind === "many" ? 1 : 0)}
                />
              </ul>
            )}
          </li>
        );
      })}
    </>
  );
}

export function MessageEditor(props: { def: ObjectDef; onClose: () => void; onSave: (paths: string[]) => void }) {
  const { def } = props;
  const g = useGraph(def);
  const [nodes, setNodes] = useState(() => nodesOf(def.publish_expand ?? []));
  // na start otwarte wszystko, co prowadzi do zaznaczonych — widać od razu całe drzewo komunikatu
  const [open, setOpen] = useState(() => {
    const start = nodesOf(def.publish_expand ?? []);
    return new Set([...start].filter((p) => [...start].some((o) => o.startsWith(`${p}.`))));
  });

  // relacje korzenia i obiektów na zaznaczonych ścieżkach — potrzebne do drzewa i podglądu
  useEffect(() => {
    g.ensure(def.key);
    for (const f of def.fields) if (f.type === "reference" && f.reference) g.ensure(f.reference);
    const walk = (key: string, prefix: string) => {
      for (const r of g.rels[key] ?? []) {
        if (nodes.has(prefix + r.name) || open.has(prefix + r.name)) {
          g.ensure(r.target);
          walk(r.target, `${prefix}${r.name}.`);
        }
      }
    };
    walk(def.key, "");
  });

  const onCheck = (path: string, on: boolean, target: string) => {
    setNodes((cur) => {
      const next = new Set(cur);
      if (on) nodesOf([path]).forEach((p) => next.add(p));
      else for (const p of cur) if (p === path || p.startsWith(`${path}.`)) next.delete(p);
      return next;
    });
    if (on) onOpen(path, true, target);
  };
  const onOpen = (path: string, on: boolean, target: string) => {
    if (on) g.ensure(target);
    setOpen((cur) => {
      const next = new Set(cur);
      if (on && path.split(".").length < MAX_DEPTH) next.add(path);
      else next.delete(path);
      return next;
    });
  };

  const preview = useMemo(
    () =>
      JSON.stringify(
        { event: `${def.key}.created`, object: def.key, record: skeleton(g, def.key, nodes, "") },
        null,
        2,
      ),
    [g.rels, g.defs, nodes, def.key],
  );

  return (
    <Modal
      title={fill(t("msg.title"), { name: def.name || def.key })}
      large
      onClose={props.onClose}
      onSubmit={() => props.onSave(leavesOf(nodes))}
    >
      <div className="grid gap-4 md:grid-cols-2">
        <section className="min-w-0">
          <p className="mb-2 text-xs text-muted">{fill(t("msg.treeHint"), { max: MAX_DEPTH })}</p>
          <div className="max-h-[65vh] overflow-auto rounded border border-line p-2 text-sm">
            <div className="mb-1 text-xs font-medium">
              {def.name || def.key} <code className="font-normal text-muted">{def.key}</code>
            </div>
            <ul aria-label={def.key}>
              <Branch g={g} objKey={def.key} prefix="" depth={1} manyAbove={0} nodes={nodes} open={open} onCheck={onCheck} onOpen={onOpen} />
            </ul>
          </div>
          <p className="mt-1 text-xs text-muted">{fill(t("msg.selected"), { n: leavesOf(nodes).length })}</p>
        </section>
        <section className="min-w-0">
          <h3 className="mb-1 text-xs font-semibold">{t("msg.preview")}</h3>
          <pre
            aria-label={t("msg.preview")}
            className="max-h-[65vh] overflow-auto rounded border border-line bg-raised p-2 font-mono text-[11px] leading-4"
          >
            {preview}
          </pre>
          <p className="mt-1 text-xs text-muted">{t("msg.previewHint")}</p>
        </section>
      </div>
    </Modal>
  );
}

/** Zapisane ścieżki jako wcięte drzewo do karty „Relacje” (bez wczytywania grafu): rodzic przed dziećmi,
 * rodzeństwo w kolejności zapisu. */
export function MessageSummary(props: { def: ObjectDef; paths: string[] }) {
  const { def } = props;
  const g = useGraph(def);
  const all = [...nodesOf(props.paths)];
  // relacje i definicje obiektów na zaznaczonych ścieżkach — po nich są etykiety zamiast kluczy API
  useEffect(() => {
    g.ensure(def.key);
    const walk = (key: string, prefix: string) => {
      for (const r of g.rels[key] ?? []) {
        if (all.includes(prefix + r.name)) {
          g.ensure(r.target);
          g.ensure(r.source);
          walk(r.target, `${prefix}${r.name}.`);
        }
      }
    };
    walk(def.key, "");
  });
  const labelOf = (path: string): string => {
    let key = def.key;
    let label = path;
    let prefix = "";
    for (const seg of path.split(".")) {
      const r = g.rels[key]?.find((x) => x.name === seg);
      if (!r) return seg;
      label = relationLabel(g, r);
      key = r.target;
      prefix += `${seg}.`;
    }
    return label;
  };
  const ordered: string[] = [];
  const visit = (parent: string) => {
    for (const p of all) {
      const cut = p.lastIndexOf(".");
      if ((cut < 0 ? "" : p.slice(0, cut)) === parent) {
        ordered.push(p);
        visit(p);
      }
    }
  };
  visit("");
  return (
    <ul className="text-xs" aria-label={t("msg.preview")}>
      <li className="font-medium">{def.name || def.key}</li>
      {ordered.map((p) => {
        const depth = p.split(".").length;
        return (
          <li key={p} style={{ paddingLeft: `${depth * 0.9}rem` }} title={p}>
            <span className="text-muted">└ </span>
            {labelOf(p)}
          </li>
        );
      })}
    </ul>
  );
}
