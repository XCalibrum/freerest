/** Pola konfiguracji usługi albo operacji wg opisu rodzaju (`types.ts`). Każda zmiana pola idzie do `onSave`. */

import { t } from "../../shared/i18n";
import { ChipsSelect, SwitchField, TextField } from "../design_system";
import { jsonText } from "./data";
import { getIn, setIn, type FieldSpec } from "./types";
import "./messages";

type Cfg = Record<string, unknown>;

export function ConfigFields<T extends Cfg>(props: { cfg: T; fields: FieldSpec[]; onSave: (cfg: T) => void; onBadJson: () => void }) {
  const set = (key: string, value: unknown) => props.onSave(setIn(props.cfg, key, value) as T);
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {props.fields
        .filter((f) => !f.when || f.when(props.cfg))
        .map((f) => {
          const label = t(`conn.f.${f.label ?? f.key}`);
          const value = getIn(props.cfg, f.key);
          if (f.type === "choice")
            return (
              <ChipsSelect key={f.key} label={label} options={f.choices ?? []} value={String(value ?? f.choices?.[0] ?? "")} onSelect={(v) => set(f.key, v)} />
            );
          if (f.type === "switch") return <SwitchField key={f.key} label={label} checked={value !== false} onChange={(v) => set(f.key, v)} />;
          if (f.type === "list")
            return (
              <TextField
                key={f.key}
                label={label}
                value={Array.isArray(value) ? value.join(", ") : ""}
                onCommit={(text) =>
                  set(
                    f.key,
                    text
                      .split(",")
                      .map((s) => s.trim())
                      .filter(Boolean),
                  )
                }
              />
            );
          if (f.type === "json")
            return (
              <div key={f.key} className="sm:col-span-2">
                <TextField
                  label={label}
                  value={jsonText(value)}
                  multiline
                  rows={3}
                  onCommit={(text) => {
                    if (!text.trim()) return set(f.key, {});
                    try {
                      set(f.key, JSON.parse(text));
                    } catch {
                      props.onBadJson();
                    }
                  }}
                />
              </div>
            );
          return <TextField key={f.key} label={label} value={String(value ?? "")} onCommit={(v) => set(f.key, v.trim())} />;
        })}
    </div>
  );
}
