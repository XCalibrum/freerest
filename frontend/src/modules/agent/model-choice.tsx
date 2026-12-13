/** Wybór modelu i poziomu myślenia: pola do Ustawień i przycisk z panelem w czacie. */

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../../shared/api";
import { t } from "../../shared/i18n";
import { ChipsSelect, Icon, LookupField } from "../design_system";
import "./messages";

/** Co oferuje wybrany silnik. `model` i `effort` to wartości domyślne z Ustawień. */
export type ModelOptions = {
  engine: string;
  models: string[];
  efforts: string[];
  model: string;
  effort: string;
  problem: string;
};
/** Puste pole = wartość domyślna. */
export type Choice = { model: string; effort: string };

/** `version` zmienia się, gdy trzeba pobrać listę od nowa (np. po zmianie adresu API). */
export function useModelOptions(version: unknown = 0): ModelOptions | null {
  const [options, setOptions] = useState<ModelOptions | null>(null);
  useEffect(() => {
    let live = true;
    api<ModelOptions | null>("/api/agent/models")
      .then((d) => live && setOptions(d?.models ? d : null))
      .catch(() => live && setOptions(null)); // nazwę modelu da się wpisać ręcznie
    return () => {
      live = false;
    };
  }, [version]);
  return options;
}

const effortLabel = (effort: string) => t(`agent.effort.${effort || "default"}`);

export function ModelField(props: {
  value: string;
  onChange: (model: string) => void;
  options: ModelOptions | null;
  placeholder?: string;
}) {
  const { options } = props;
  // lista z serwera plus wpisana nazwa: serwer nie musi podawać listy
  const search = useCallback(
    (query: string) => {
      const typed = query.trim();
      const found = (options?.models ?? []).filter((m) => m.toLowerCase().includes(typed.toLowerCase()));
      const names = typed && !found.includes(typed) ? [...found, typed] : found;
      return Promise.resolve(names.map((m) => ({ value: m, label: m })));
    },
    [options],
  );
  return (
    <div>
      <LookupField
        label={t("agent.model")}
        value={props.value}
        onChange={props.onChange}
        search={search}
        placeholder={props.placeholder}
      />
      {options?.problem && <p className="mt-1 text-xs text-muted">{`${options.problem} ${t("agent.typeModel")}`}</p>}
    </div>
  );
}

export function EffortField(props: { value: string; onChange: (effort: string) => void; efforts: string[] }) {
  const levels = ["", ...props.efforts];
  return (
    <ChipsSelect
      label={t("agent.effort")}
      options={levels.map(effortLabel)}
      value={effortLabel(props.value)}
      onSelect={(label) => props.onChange(levels.find((e) => effortLabel(e) === label) ?? "")}
    />
  );
}

/** Przycisk w polu wiadomości: pokazuje bieżący wybór, otwiera panel zmiany. */
export function ChoiceButton(props: {
  options: ModelOptions;
  value: Choice;
  onChange: (choice: Choice) => void;
  disabled?: boolean;
}) {
  const { options, value } = props;
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (e: MouseEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", outside);
    return () => document.removeEventListener("mousedown", outside);
  }, [open]);

  const model = value.model || options.model || t("agent.modelDefaultShort");
  const effort = value.effort || options.effort;
  return (
    <div
      ref={box}
      className="relative min-w-0"
      onKeyDown={(e) => {
        // Escape w otwartej liście modeli zamyka najpierw ją
        if (e.key !== "Escape" || !open || e.defaultPrevented) return;
        setOpen(false);
        button.current?.focus();
      }}
    >
      <button
        ref={button}
        type="button"
        aria-label={t("agent.choice")}
        title={t("agent.choice")}
        aria-expanded={open}
        disabled={props.disabled}
        onClick={() => setOpen(!open)}
        className="flex h-8 max-w-full items-center gap-1 rounded-lg px-2 text-xs text-muted transition-colors hover:bg-raised hover:text-ink disabled:cursor-not-allowed disabled:opacity-50"
      >
        <span className="truncate">{model}</span>
        {effort && <span className="shrink-0">· {effortLabel(effort)}</span>}
        <Icon name="chevron" className={`h-3 w-3 shrink-0 ${open ? "rotate-90" : "-rotate-90"}`} />
      </button>
      {open && (
        <div
          role="group"
          aria-label={t("agent.choice")}
          className="absolute bottom-full left-0 z-20 mb-2 grid w-80 max-w-[80vw] gap-3 rounded-xl border border-line bg-surface p-3 shadow-lg"
        >
          <ModelField
            value={value.model}
            onChange={(next) => props.onChange({ ...value, model: next })}
            options={options}
            placeholder={options.model || t("agent.modelDefaultShort")}
          />
          <EffortField
            value={value.effort}
            onChange={(next) => props.onChange({ ...value, effort: next })}
            efforts={options.efforts}
          />
        </div>
      )}
    </div>
  );
}
