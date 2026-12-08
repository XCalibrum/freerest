/** Środkowa kolumna edytora: lista reguł i panel reguły (źródło, transformacje, usunięcie). */

import { useState } from "react";
import { t } from "../../shared/i18n";
import { Area, Badge, Button, ChipsSelect, Field as TextInput, IconButton, Row, RowList, TextField } from "../design_system";
import { sourceOf, type Rule, type Transform } from "./logic";

export type Catalog = { name: string; description: string; params: Record<string, { type: string; required: boolean }> }[];
type Mode = "path" | "const" | "template";
const MODES: Mode[] = ["path", "const", "template"];

export function modeOf(rule: Rule): Mode {
  if (rule.template !== undefined) return "template";
  if (rule.const !== undefined) return "const";
  return "path";
}

export function RulesList(props: {
  rules: Rule[];
  selected: number | null;
  onSelect: (index: number) => void;
  onOpenLoop: (index: number) => void;
  onRemove: (index: number) => void;
  onHover: (index: number | null) => void;
}) {
  if (props.rules.length === 0) return <p className="px-3 py-4 text-sm text-muted">{t("map.noRules")}</p>;
  return (
    <RowList>
      {props.rules.map((r, i) => (
        <div key={i} onMouseEnter={() => props.onHover(i)} onMouseLeave={() => props.onHover(null)} className={props.selected === i ? "bg-accent/10" : ""}>
          <Row
            title={`${r.foreach ? r.foreach.target : r.target} ← ${sourceOf(r)}`}
            subtitle={(r.transform ?? []).map((tr) => tr.name).join(" → ") || undefined}
            badge={r.foreach ? t("map.loop") : undefined}
            onClick={() => (r.foreach ? props.onOpenLoop(i) : props.onSelect(i))}
            actions={<IconButton label={`${t("map.removeRule")}: ${r.foreach ? r.foreach.target : r.target}`} icon="trash" variant="danger" onClick={() => props.onRemove(i)} />}
          />
        </div>
      ))}
    </RowList>
  );
}

function TransformRow(props: {
  tr: Transform;
  index: number;
  count: number;
  catalog: Catalog;
  onChange: (tr: Transform) => void;
  onMove: (delta: number) => void;
  onRemove: () => void;
}) {
  const [error, setError] = useState("");
  const params = Object.keys(props.catalog.find((c) => c.name === props.tr.name)?.params ?? {});
  return (
    <li className="grid gap-1 rounded-lg border border-line p-2">
      <div className="flex items-center gap-1">
        <Badge tone="violet">{props.tr.name}</Badge>
        <span className="ml-auto" />
        {props.index > 0 && <IconButton label={`${t("map.moveUp")}: ${props.tr.name}`} icon="chevron" onClick={() => props.onMove(-1)} />}
        {props.index < props.count - 1 && <IconButton label={`${t("map.moveDown")}: ${props.tr.name}`} icon="expand" onClick={() => props.onMove(1)} />}
        <IconButton label={`${t("map.removeTransform")}: ${props.tr.name}`} icon="trash" variant="danger" onClick={props.onRemove} />
      </div>
      {params.length > 0 && (
        <TextField
          label={`${t("map.args")} (${params.join(", ")})`}
          value={props.tr.args && Object.keys(props.tr.args).length ? JSON.stringify(props.tr.args) : ""}
          onCommit={(text) => {
            try {
              props.onChange({ ...props.tr, args: text.trim() ? JSON.parse(text) : {} });
              setError("");
            } catch {
              setError(t("map.badJson"));
            }
          }}
        />
      )}
      {error && <span className="text-xs text-danger">{error}</span>}
    </li>
  );
}

export function RulePanel(props: { rule: Rule; catalog: Catalog; onChange: (rule: Rule) => void; onRemove: () => void; onClose: () => void }) {
  const [adding, setAdding] = useState("");
  const rule = props.rule;
  const mode = modeOf(rule);
  const labels = MODES.map((m) => t(`map.mode.${m}`));
  const transforms = rule.transform ?? [];
  const setMode = (m: Mode) => {
    const base: Rule = { target: rule.target, transform: rule.transform };
    if (m === "path") props.onChange({ ...base, source: typeof rule.source === "string" ? rule.source : "" });
    if (m === "const") props.onChange({ ...base, const: "" });
    if (m === "template") props.onChange({ ...base, template: typeof rule.source === "string" && rule.source ? `{{${rule.source}}}` : "" });
  };
  const setTransforms = (next: Transform[]) => props.onChange({ ...rule, transform: next });
  return (
    <section aria-label={t("map.rulePanel")} className="grid gap-3 border-t border-line p-3">
      <div className="flex items-center gap-2">
        <h3 className="text-sm font-semibold">{rule.target}</h3>
        <span className="ml-auto" />
        <Button variant="ghost" onClick={props.onClose}>
          {t("common.close")}
        </Button>
      </div>
      <ChipsSelect label={t("map.source")} options={labels} value={t(`map.mode.${mode}`)} onSelect={(l) => setMode(MODES[labels.indexOf(l)] ?? "path")} />
      {mode === "path" && (
        <TextInput label={t("map.sourcePath")} value={typeof rule.source === "string" ? rule.source : (rule.source ?? []).join(", ")} onChange={(v) => props.onChange({ ...rule, source: v.includes(",") ? v.split(",").map((s) => s.trim()) : v })} />
      )}
      {mode === "const" && <TextInput label={t("map.constValue")} value={String(rule.const ?? "")} onChange={(v) => props.onChange({ ...rule, const: v })} />}
      {mode === "template" && (
        <>
          <Area label={t("map.template")} value={rule.template ?? ""} onChange={(v) => props.onChange({ ...rule, template: v })} rows={3} />
          <span className="text-xs text-muted">{t("map.templateHint")}</span>
        </>
      )}
      <div className="grid gap-2">
        <span className="text-xs font-medium uppercase tracking-wide text-muted">{t("map.transforms")}</span>
        <ul className="grid gap-2">
          {transforms.map((tr, i) => (
            <TransformRow
              key={`${tr.name}-${i}`}
              tr={tr}
              index={i}
              count={transforms.length}
              catalog={props.catalog}
              onChange={(next) => setTransforms(transforms.map((x, j) => (j === i ? next : x)))}
              onMove={(d) => {
                const next = [...transforms];
                const [item] = next.splice(i, 1);
                next.splice(i + d, 0, item!);
                setTransforms(next);
              }}
              onRemove={() => setTransforms(transforms.filter((_, j) => j !== i))}
            />
          ))}
        </ul>
        <ChipsSelect label={t("map.addTransform")} options={props.catalog.map((c) => c.name)} value={adding} onSelect={setAdding} />
        <div>
          <Button
            icon="plus"
            disabled={!adding}
            onClick={() => {
              setTransforms([...transforms, { name: adding, args: {} }]);
              setAdding("");
            }}
          >
            {t("map.addTransform")}
          </Button>
        </div>
      </div>
      <div>
        <Button variant="danger" icon="trash" onClick={props.onRemove}>
          {t("map.removeRule")}
        </Button>
      </div>
    </section>
  );
}
