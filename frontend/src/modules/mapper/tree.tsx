/** Drzewo pól schematu: rozwijanie, typ, wymagane i zmapowane, wyszukiwarka, przeciąganie i klik-klik. */

import { useState } from "react";
import { t } from "../../shared/i18n";
import { Icon } from "../design_system";
import { type Field } from "./logic";

type Props = {
  label: string;
  side: "source" | "target";
  fields: Field[];
  selected?: string;
  mapped?: Set<string>;
  highlight?: string;
  onPick: (field: Field) => void;
  onDragStart?: (field: Field) => void;
  onDrop?: (field: Field) => void;
  onHover?: (path: string) => void;
};

function matches(field: Field, query: string): boolean {
  return !query || field.full.toLowerCase().includes(query) || field.children.some((c) => matches(c, query));
}

function Node(props: Props & { field: Field; depth: number; query: string; open: Set<string>; toggle: (p: string) => void }) {
  const f = props.field;
  const isOpen = props.open.has(f.full) || props.query !== "";
  const mapped = props.mapped?.has(f.full);
  if (!matches(f, props.query)) return null;
  const active = props.selected === f.full || props.highlight === f.full;
  return (
    <li>
      <div className="flex items-center gap-1" style={{ paddingLeft: props.depth * 14 }}>
        {f.children.length ? (
          <button
            type="button"
            aria-label={`${isOpen ? t("map.collapse") : t("map.expand")}: ${f.name}`}
            className="rounded p-0.5 text-muted hover:bg-raised"
            onClick={() => props.toggle(f.full)}
          >
            <Icon name="chevron" className={`h-3.5 w-3.5 transition-transform ${isOpen ? "rotate-90" : ""}`} />
          </button>
        ) : (
          <span className="inline-block w-[18px]" />
        )}
        <button
          type="button"
          data-field={`${props.side}:${f.full}`}
          aria-label={`${props.side === "source" ? t("map.sourceField") : t("map.targetField")} ${f.full}`}
          aria-pressed={active}
          draggable={props.side === "source"}
          onDragStart={(e) => {
            e.dataTransfer?.setData("text/plain", f.full);
            props.onDragStart?.(f);
          }}
          onDragOver={(e) => props.side === "target" && e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            props.onDrop?.(f);
          }}
          onClick={() => props.onPick(f)}
          onMouseEnter={() => props.onHover?.(f.full)}
          onMouseLeave={() => props.onHover?.("")}
          className={`flex min-w-0 flex-1 items-center gap-2 rounded-md px-1.5 py-1 text-left text-sm transition-colors ${
            active ? "bg-accent/15 ring-1 ring-accent" : "hover:bg-raised"
          }`}
        >
          <span className="truncate font-mono text-xs">{f.name}</span>
          {f.required && props.side === "target" && (
            <span className="text-danger" title={t("map.required")}>
              *
            </span>
          )}
          <span className="ml-auto shrink-0 text-[10px] uppercase text-muted">{f.type}</span>
          {mapped && <Icon name="check" className="h-3.5 w-3.5 text-accent" />}
        </button>
      </div>
      {isOpen && f.children.length > 0 && (
        <ul>
          {f.children.map((c) => (
            <Node key={c.full} {...props} field={c} depth={props.depth + 1} />
          ))}
        </ul>
      )}
    </li>
  );
}

export function FieldTree(props: Props) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<Set<string>>(() => new Set(props.fields.map((f) => f.full)));
  const toggle = (path: string) => {
    const next = new Set(open);
    if (next.has(path)) next.delete(path);
    else next.add(path);
    setOpen(next);
  };
  return (
    <section aria-label={props.label} className="flex min-h-0 flex-col gap-2 rounded-xl border border-line bg-surface p-3">
      <h2 className="text-xs font-medium uppercase tracking-wide text-muted">{props.label}</h2>
      <input
        className="h-8 rounded-lg border border-line bg-bg px-2 text-sm"
        placeholder={t("map.search")}
        aria-label={`${t("map.search")}: ${props.label}`}
        value={query}
        onChange={(e) => setQuery(e.target.value.toLowerCase())}
      />
      {props.fields.length === 0 ? (
        <p className="text-sm text-muted">{t("map.noSchema")}</p>
      ) : (
        <ul className="max-h-[60vh] overflow-auto" data-tree={props.side}>
          {props.fields.map((f) => (
            <Node key={f.full} {...props} field={f} depth={0} query={query} open={open} toggle={toggle} />
          ))}
        </ul>
      )}
    </section>
  );
}
