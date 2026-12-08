/** Logika edytora mappingu bez UI: węzły drzew, zakresy pętli `foreach`, reguły, auto-mapowanie, próbka wejścia. */

export type TreeNode = {
  path: string;
  name: string;
  type: string;
  required: boolean;
  is_array: boolean;
  masked?: boolean;
  children: TreeNode[];
};

export type Transform = { name: string; args?: Record<string, unknown> };
export type Rule = {
  target?: string;
  source?: string | string[];
  const?: unknown;
  template?: string;
  transform?: Transform[];
  foreach?: { source: string; target: string; rules: Rule[] };
};

/** Węzeł z pełną ścieżką, jaką widzi silnik (`request.body.Items[].Sku`, `item.Sku`). */
export type Field = Omit<TreeNode, "children"> & { full: string; children: Field[] };

export function withPrefix(nodes: TreeNode[], prefix: string): Field[] {
  return nodes.map((n) => ({
    ...n,
    full: prefix ? `${prefix}.${n.path}` : n.path,
    children: withPrefix(n.children, prefix),
  }));
}

/** Dzieci tablicy jako drzewo zawężone do elementu: `Items[].Sku` → `item.Sku` (źródło) albo `sku` (cel). */
export function scopeChildren(node: Field, newPrefix: string): Field[] {
  const cut = `${node.full}[].`;
  const strip = (f: Field): Field => ({
    ...f,
    full: newPrefix ? `${newPrefix}.${f.full.slice(cut.length)}` : f.full.slice(cut.length),
    children: f.children.map(strip),
  });
  return node.children.map(strip);
}

export function flatten(nodes: Field[]): Field[] {
  return nodes.flatMap((n) => [n, ...flatten(n.children)]);
}

export function mappedTargets(rules: Rule[]): Set<string> {
  return new Set(rules.map((r) => (r.foreach ? r.foreach.target : r.target ?? "")).filter(Boolean));
}

export function sourceOf(rule: Rule): string {
  if (rule.foreach) return rule.foreach.source;
  if (Array.isArray(rule.source)) return rule.source.join(" + ");
  if (rule.source) return rule.source;
  if (rule.template !== undefined) return rule.template;
  return JSON.stringify(rule.const ?? null);
}

/** Nowa reguła z przeciągnięcia: tablica na tablicę daje pętlę `foreach`. */
export function ruleFor(source: Field, target: Field): Rule {
  if (source.is_array && target.is_array && source.children.length && target.children.length)
    return { foreach: { source: source.full, target: target.full, rules: [] } };
  return { target: target.full, source: source.full };
}

/** Rule z tym samym celem zastępuje poprzednią. */
export function upsert(rules: Rule[], rule: Rule): Rule[] {
  const target = rule.foreach ? rule.foreach.target : rule.target;
  const rest = rules.filter((r) => (r.foreach ? r.foreach.target : r.target) !== target);
  return [...rest, rule];
}

const norm = (name: string) => name.replace(/[_\-\s]/g, "").toLowerCase();

/** Reguły dla niezmapowanych pól celu o tej samej nazwie co pole źródła (bez względu na wielkość liter, `_` i camelCase). */
export function autoMap(rules: Rule[], sources: Field[], targets: Field[]): Rule[] {
  const mapped = mappedTargets(rules);
  const byName = new Map<string, Field>();
  for (const s of flatten(sources)) if (!s.children.length && !s.full.includes("[]")) byName.set(norm(s.name), s);
  let out = rules;
  for (const t of flatten(targets)) {
    if (t.children.length || t.full.includes("[]") || mapped.has(t.full)) continue;
    const s = byName.get(norm(t.name));
    if (s) out = upsert(out, { target: t.full, source: s.full });
  }
  return out;
}

/** Przykładowe dane ze schematu JSON (podgląd na żywo). */
export function sample(schema: unknown, name = "", depth = 0): unknown {
  if (!schema || typeof schema !== "object" || depth > 8) return name || "tekst";
  const s = schema as { type?: string | string[]; properties?: Record<string, unknown>; items?: unknown; enum?: unknown[] };
  if (s.enum?.length) return s.enum[0];
  const type = Array.isArray(s.type) ? s.type.find((x) => x !== "null") : s.type;
  if (type === "object" || s.properties) {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(s.properties ?? {})) out[k] = sample(v, k, depth + 1);
    return out;
  }
  if (type === "array") return [sample(s.items, name, depth + 1)];
  if (type === "integer" || type === "number") return 1;
  if (type === "boolean") return true;
  return name || "tekst";
}

/** Reguły zagnieżdżone pod ścieżką pętli (indeksy kolejnych `foreach`) i ich podmiana. */
export function rulesAt(rules: Rule[], scope: number[]): Rule[] {
  return scope.reduce((acc, i) => acc[i]?.foreach?.rules ?? [], rules);
}

export function replaceAt(rules: Rule[], scope: number[], next: Rule[]): Rule[] {
  if (scope.length === 0) return next;
  const [head, ...rest] = scope;
  return rules.map((r, i) =>
    i === head && r.foreach ? { foreach: { ...r.foreach, rules: replaceAt(r.foreach.rules, rest, next) } } : r,
  );
}
