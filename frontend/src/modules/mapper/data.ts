/** Dane edytora: łącznik, plan strony mappingu połączenia z backendu (źródła, cel, reguły), zapis reguł
 * do `routes` łącznika i przykładowe wejście. */

import { useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import type { Connector, Route, Rule as ConnRule } from "../connectors";
import { sample, withPrefix, type Field, type Rule, type TreeNode } from "./logic";

export type Side = "zadanie" | "odpowiedz" | "blad";
type Schema = Record<string, unknown> | null;
type Plan = { sources: { prefix: string; schema: Schema }[]; target: Schema; rules: Rule[] };

/** Przykładowy kontekst wejścia (wygenerowany ze schematów źródła). */
function sampleInput(p: Plan): Record<string, unknown> {
  const ctx: Record<string, unknown> = {};
  for (const { prefix, schema } of p.sources) {
    const [head, sub] = prefix.split(".");
    if (!head) continue;
    const value = sample(schema);
    ctx[head] = sub ? { ...((ctx[head] as Record<string, unknown>) ?? {}), [sub]: value } : value;
  }
  return ctx;
}

async function tree(schema: Schema): Promise<TreeNode[]> {
  if (!schema) return [];
  return api<TreeNode[]>("/api/mapping/tree", { method: "POST", json: { schema } });
}

function withRules(route: Route, side: Side, ruleIdx: number, next: Rule[]): Route {
  const rules = next as ConnRule[];
  if (side === "zadanie") return { ...route, request_mapping: rules };
  if (side === "odpowiedz") return { ...route, response_mapping: rules };
  return { ...route, errors: route.errors.map((e, i) => (i === ruleIdx ? { ...e, mapping: rules } : e)) };
}

export function useMapperData(slug: string, opId: string, side: Side, ruleIdx: number) {
  const [conn, setConn] = useState<Connector | null>(null);
  const [sources, setSources] = useState<Field[]>([]);
  const [targets, setTargets] = useState<Field[]>([]);
  const [targetSchema, setTargetSchema] = useState<Schema>(null);
  const [rules, setRules] = useState<Rule[]>([]);
  const [input, setInput] = useState("{}");
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    void (async () => {
      try {
        const c = await api<Connector>(`/api/connectors/${slug}`);
        const query = side === "blad" ? `?index=${ruleIdx}` : "";
        const p = await api<Plan>(`/api/connectors/${slug}/mapping/${opId}/${side}${query}`);
        const srcTrees = await Promise.all(p.sources.map(async ({ prefix, schema }) => withPrefix(await tree(schema), prefix)));
        const dst = withPrefix(await tree(p.target), "");
        if (!alive) return;
        setConn(c);
        setSources(srcTrees.flat());
        setTargets(dst);
        setTargetSchema(p.target);
        setRules(p.rules);
        setInput(JSON.stringify(sampleInput(p), null, 2));
        setError("");
      } catch (e) {
        if (alive) setError(apiMessage(e));
      }
    })();
    return () => {
      alive = false;
    };
  }, [slug, opId, side, ruleIdx]);

  /** Zapis reguł strony (PATCH `routes` łącznika). Zwraca komunikat błędu albo pusty tekst. */
  const save = async (next: Rule[]): Promise<string> => {
    setRules(next);
    if (!conn) return "";
    const routes = conn.routes.map((r) => (r.exposed_op === opId ? withRules(r, side, ruleIdx, next) : r));
    try {
      setConn(await api<Connector>(`/api/connectors/${slug}`, { method: "PATCH", json: { routes } }));
      return "";
    } catch (e) {
      return apiMessage(e);
    }
  };
  return { conn, sources, targets, targetSchema, rules, input, setInput, error, save };
}
