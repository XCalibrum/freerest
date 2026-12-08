/** mapper (F14): edytor mappingu drag & drop na dwóch drzewach pól połączenia operacji łącznika.
 * `/lacznik/:slug/polaczenie/:opId/mapowanie/:side` (`zadanie` | `odpowiedz`) i `.../mapowanie/blad/:i`. */

import { useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../../shared/api";
import { t } from "../../shared/i18n";
import { Area, Badge, Button, ErrorNote, Page } from "../design_system";
import { useMapperData, type Side } from "./data";
import { Lines, type Link } from "../design_system";
import { autoMap, flatten, mappedTargets, replaceAt, ruleFor, rulesAt, scopeChildren, upsert, type Field, type Rule } from "./logic";
import { RulePanel, RulesList, modeOf, type Catalog } from "./rules";
import { FieldTree } from "./tree";
import "./messages";

type Issue = { code: string; path: string; message: string };

export function MapperPage() {
  const params = useParams();
  const slug = params.slug ?? "";
  const opId = params.opId ?? "";
  const side: Side = params.ruleIdx !== undefined ? "blad" : params.side === "odpowiedz" ? "odpowiedz" : "zadanie";
  const ruleIdx = Number(params.ruleIdx ?? -1);
  const data = useMapperData(slug, opId, side, ruleIdx);
  const [catalog, setCatalog] = useState<Catalog>([]);
  const [scope, setScope] = useState<number[]>([]);
  const [picked, setPicked] = useState<Field | null>(null);
  const [dragged, setDragged] = useState<Field | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [result, setResult] = useState<unknown>(null);
  const [error, setError] = useState("");
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    void api<Catalog>("/api/mapping/transforms").then(setCatalog).catch(() => setCatalog([]));
  }, []);

  // pola w bieżącym zakresie: wejście w pętlę zawęża drzewa do elementu (`item.*` i pola elementu celu)
  const { sources, targets, labels } = useMemo(() => {
    let src = data.sources;
    let dst = data.targets;
    const names: string[] = [];
    let level = data.rules;
    for (const i of scope) {
      const loop = level[i]?.foreach;
      if (!loop) break;
      const s = flatten(src).find((f) => f.full === loop.source);
      const d = flatten(dst).find((f) => f.full === loop.target);
      src = s ? scopeChildren(s, "item") : [];
      dst = d ? scopeChildren(d, "") : [];
      names.push(loop.target);
      level = loop.rules;
    }
    return { sources: src, targets: dst, labels: names };
  }, [data.sources, data.targets, data.rules, scope]);
  const rules = rulesAt(data.rules, scope);

  const preview = async (all: Rule[], inputText = data.input) => {
    let input: unknown;
    try {
      input = JSON.parse(inputText || "{}");
    } catch {
      setIssues([{ code: "map.badJson", path: "", message: t("map.badJson") }]);
      return;
    }
    try {
      const res = await api<{ result: unknown; issues: Issue[] }>("/api/mapping/preview", {
        method: "POST",
        json: { rules: all, input, target_schema: data.targetSchema },
      });
      setResult(res.result);
      setIssues(res.issues);
    } catch {
      setIssues([]);
    }
  };
  useEffect(() => {
    if (data.conn) void preview(data.rules);
    // podgląd po wczytaniu łącznika
  }, [data.conn?.id, data.targetSchema]);

  const commit = async (scoped: Rule[]) => {
    const all = replaceAt(data.rules, scope, scoped);
    setError(await data.save(all));
    void preview(all);
  };
  const connect = (source: Field, target: Field) => {
    setPicked(null);
    setDragged(null);
    const next = upsert(rules, ruleFor(source, target));
    void commit(next);
    const created = next.length - 1;
    if (next[created]?.foreach) setScope([...scope, created]);
  };
  const pickSource = (f: Field) => {
    const rule = editing !== null ? rules[editing] : undefined;
    if (rule && modeOf(rule) === "template") {
      void commit(rules.map((r, i) => (i === editing ? { ...r, template: `${r.template ?? ""}{{${f.full}}}` } : r)));
      return;
    }
    setPicked(picked?.full === f.full ? null : f);
  };
  const links: Link[] = rules.flatMap((r, i) => {
    const source = r.foreach ? r.foreach.source : typeof r.source === "string" ? r.source : "";
    const target = r.foreach ? r.foreach.target : (r.target ?? "");
    return source && target ? [{ key: `${i}-${source}-${target}`, source, target, index: i }] : [];
  });
  const active = hover ?? editing;
  const activeRule = active !== null ? rules[active] : undefined;
  const sideTitle = t(`map.title.${side}`);

  return (
    <Page
      title={labels.length ? `${sideTitle}: ${t("map.loopOf")} ${labels.join(" → ")}` : sideTitle}
      crumbs={[
        { label: t("map.connectors"), to: "/lacznik" },
        { label: data.conn?.name ?? slug, to: `/lacznik/${slug}` },
        { label: t("map.route"), to: `/lacznik/${slug}/polaczenie/${opId}` },
        { label: sideTitle },
      ]}
      actions={
        <>
          {scope.length > 0 && (
            <Button onClick={() => setScope(scope.slice(0, -1))} icon="collapse">
              {t("map.back")}
            </Button>
          )}
          <Button icon="sliders" onClick={() => void commit(autoMap(rules, sources, targets))}>
            {t("map.auto")}
          </Button>
        </>
      }
    >
      <div className="grid gap-4">
        {(data.error || error) && <ErrorNote label={data.error || error} />}
        <section aria-label={t("map.issues")} className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-surface px-3 py-2 text-sm">
          <span className="text-xs font-medium uppercase tracking-wide text-muted">{t("map.issues")}</span>
          {issues.length === 0 ? (
            <span className="text-muted">{t("map.noIssues")}</span>
          ) : (
            issues.map((i) => (
              <button
                key={`${i.code}-${i.path}`}
                type="button"
                className="rounded-full border border-danger/40 bg-danger/10 px-2 py-0.5 text-xs"
                onClick={() => box.current?.querySelector(`[data-field="target:${i.path}"]`)?.scrollIntoView?.({ block: "center" })}
              >
                {i.message}
              </button>
            ))
          )}
        </section>
        {picked && <p className="text-sm text-muted">{t("map.pickHint").replace("{path}", picked.full)}</p>}
        <div ref={box} className="relative grid gap-4 lg:grid-cols-[1fr_1.2fr_1fr]">
          <FieldTree
            label={t("map.source")}
            side="source"
            fields={sources}
            selected={picked?.full}
            highlight={activeRule ? (activeRule.foreach?.source ?? (typeof activeRule.source === "string" ? activeRule.source : "")) : ""}
            onPick={pickSource}
            onDragStart={setDragged}
          />
          <section aria-label={t("map.rules")} className="rounded-xl border border-line bg-surface">
            <h2 className="px-3 pt-3 text-xs font-medium uppercase tracking-wide text-muted">
              {t("map.rules")} <Badge>{String(rules.length)}</Badge>
            </h2>
            <RulesList
              rules={rules}
              selected={editing}
              onSelect={setEditing}
              onOpenLoop={(i) => {
                setEditing(null);
                setScope([...scope, i]);
              }}
              onRemove={(i) => {
                setEditing(null);
                void commit(rules.filter((_, j) => j !== i));
              }}
              onHover={setHover}
            />
            {editing !== null && rules[editing] && (
              <RulePanel
                rule={rules[editing]!}
                catalog={catalog}
                onChange={(r) => void commit(rules.map((x, i) => (i === editing ? r : x)))}
                onRemove={() => {
                  const i = editing;
                  setEditing(null);
                  void commit(rules.filter((_, j) => j !== i));
                }}
                onClose={() => setEditing(null)}
              />
            )}
          </section>
          <FieldTree
            label={t("map.target")}
            side="target"
            fields={targets}
            mapped={mappedTargets(rules)}
            highlight={activeRule ? (activeRule.foreach?.target ?? activeRule.target) : ""}
            onPick={(f) => picked && connect(picked, f)}
            onDrop={(f) => dragged && connect(dragged, f)}
          />
          <Lines container={box} links={links} active={active} onHover={setHover} />
        </div>
        <section aria-label={t("map.preview")} className="grid gap-3 rounded-xl border border-line bg-surface p-3 lg:grid-cols-2">
          <Area
            label={t("map.input")}
            value={data.input}
            onChange={(v) => {
              data.setInput(v);
              void preview(data.rules, v);
            }}
            rows={10}
          />
          <div className="grid content-start gap-1">
            <span className="text-xs font-medium uppercase tracking-wide text-muted">{t("map.result")}</span>
            <pre aria-label={t("map.result")} className="max-h-72 overflow-auto rounded-lg bg-raised p-2 text-xs">
              {JSON.stringify(result, null, 2)}
            </pre>
          </div>
        </section>
      </div>
    </Page>
  );
}
