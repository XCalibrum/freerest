/** Karta agenta w Ustawieniach: silnik, model, dostęp do narzędzi i gotowość. */

import { useCallback, useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { t } from "../../shared/i18n";
import {
  Button,
  Card,
  ChipsSelect,
  ErrorNote,
  Field,
  LinkButton,
  TextField,
  ToggleList,
} from "../design_system";
import type { AgentStatus } from "./data";
import { EffortField, ModelField, useModelOptions, type ModelOptions } from "./model-choice";
import "./messages";

type Settings = {
  engine: string;
  claude_model: string;
  api_base_url: string;
  api_model: string;
  effort: string;
  has_api_key: boolean;
  tool_groups: string[];
  timeout_minutes: number;
  instructions: string;
  engines: { key: string }[];
  groups: { key: string }[];
};
type Save = (patch: Record<string, unknown>) => Promise<void>;

function Readiness(props: { status: AgentStatus | null; onCheck: () => void }) {
  const { status } = props;
  if (!status)
    return (
      <p role="status" className="text-sm text-muted">
        {t("agent.checking")}
      </p>
    );
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm" role="status">
      <span className={status.ready ? "text-tint-green" : "text-danger"}>
        {status.ready ? `${t("agent.ready")}${status.version && ` (${status.version})`}` : status.problem}
      </span>
      <Button variant="ghost" onClick={props.onCheck}>
        {t("agent.check")}
      </Button>
    </div>
  );
}

function ApiFields(props: { cfg: Settings; save: Save; options: ModelOptions | null }) {
  const { cfg, save } = props;
  const [key, setKey] = useState("");
  return (
    <>
      <TextField
        label={t("agent.baseUrl")}
        value={cfg.api_base_url}
        hint={t("agent.baseUrlHint")}
        onCommit={(v) => void save({ api_base_url: v })}
      />
      <div className="flex items-end gap-2">
        <div
          className="min-w-0 flex-1"
          onBlur={() => {
            if (key.trim()) void save({ api_key: key }).then(() => setKey(""));
          }}
        >
          <Field
            label={t("agent.apiKey")}
            password
            value={key}
            placeholder={cfg.has_api_key ? t("agent.keySaved") : undefined}
            onChange={setKey}
          />
        </div>
        {cfg.has_api_key && (
          <Button onClick={() => void save({ api_key: null })}>{t("agent.keyRemove")}</Button>
        )}
      </div>
      <div>
        <ModelField
          value={cfg.api_model}
          onChange={(v) => void save({ api_model: v })}
          options={props.options}
        />
        <p className="mt-1 text-xs text-muted">{t("agent.modelApi")}</p>
      </div>
    </>
  );
}

export function AgentSettingsCard() {
  const [cfg, setCfg] = useState<Settings | null>(null);
  const [status, setStatus] = useState<AgentStatus | null>(null);
  const [error, setError] = useState("");
  // po zmianie silnika, adresu albo klucza lista modeli jest inna
  const [version, setVersion] = useState(0);
  const options = useModelOptions(version);

  const check = useCallback((refresh: boolean) => {
    setStatus(null);
    api<AgentStatus>(`/api/agent/status${refresh ? "?refresh=1" : ""}`)
      .then(setStatus)
      .catch((e: unknown) => setError(apiMessage(e)));
  }, []);
  useEffect(() => {
    api<Settings | null>("/api/agent/settings")
      .then((d) => {
        if (!d?.engines) return; // backend bez agenta
        setCfg(d);
        if (d.engine) check(false);
      })
      .catch((e: unknown) => setError(apiMessage(e)));
  }, [check]);

  const save: Save = async (patch) => {
    try {
      const saved = await api<Settings>("/api/agent/settings", { method: "PUT", json: patch });
      setCfg(saved);
      if ("engine" in patch || "api_base_url" in patch || "api_key" in patch) setVersion((v) => v + 1);
      setError("");
      if (saved.engine) check(false);
    } catch (e) {
      setError(apiMessage(e));
    }
  };

  if (!cfg) return error ? <ErrorNote label={error} /> : null;
  const engines = ["", ...cfg.engines.map((e) => e.key)].map((key) => ({
    key,
    label: t(`agent.engine.${key || "off"}`),
  }));

  return (
    <Card
      title={t("agent.settings")}
      actions={
        cfg.engine ? (
          <LinkButton to="/agent" icon="chat">
            {t("agent.open")}
          </LinkButton>
        ) : undefined
      }
    >
      <div className="grid gap-4">
        <ChipsSelect
          label={t("agent.engine")}
          options={engines.map((e) => e.label)}
          value={engines.find((e) => e.key === cfg.engine)?.label ?? ""}
          onSelect={(label) => void save({ engine: engines.find((e) => e.label === label)?.key ?? "" })}
        />
        {error && <p className="text-sm text-danger">{error}</p>}
        {cfg.engine && (
          <>
            <Readiness status={status} onCheck={() => check(true)} />
            {cfg.engine === "openhands" ? (
              <ApiFields cfg={cfg} save={save} options={options} />
            ) : (
              <ModelField
                value={cfg.claude_model}
                onChange={(v) => void save({ claude_model: v })}
                options={options}
                placeholder={t("agent.modelDefaultShort")}
              />
            )}
            {options && options.engine === cfg.engine && (
              <EffortField
                value={cfg.effort}
                onChange={(v) => void save({ effort: v })}
                efforts={options.efforts}
              />
            )}
            <ToggleList
              label={t("agent.groups")}
              options={cfg.groups.map((g) => ({ key: g.key, label: t(`agent.group.${g.key}`) }))}
              selected={cfg.tool_groups}
              onToggle={(group, on) =>
                void save({
                  tool_groups: on
                    ? [...cfg.tool_groups, group]
                    : cfg.tool_groups.filter((g) => g !== group),
                })
              }
            />
            <TextField
              label={t("agent.timeout")}
              value={String(cfg.timeout_minutes)}
              number
              onCommit={(v) => void save({ timeout_minutes: v })}
            />
            <TextField
              label={t("agent.instructions")}
              value={cfg.instructions}
              multiline
              prose
              rows={3}
              onCommit={(v) => void save({ instructions: v })}
            />
            <p className="text-xs text-muted">{t("agent.access")}</p>
          </>
        )}
      </div>
    </Card>
  );
}
