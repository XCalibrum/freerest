/** generators: karta generatora eventów/komunikatów (W4) — scenariusz, źródło, tempo, postęp i stop. */

import { useEffect, useRef, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import {
  Area,
  Badge,
  Button,
  Card,
  ChipsSelect,
  Field,
  Row,
  RowList,
} from "../design_system";
import type { ObjectDef } from "../objects";
import { RecordPicker } from "./record-picker";

registerMessages({
  "gen.title": "Generator",
  "gen.scenario.single": "pojedynczy",
  "gen.scenario.series": "seria",
  "gen.scenario.stream": "strumień",
  "gen.scenario.burst": "burst",
  "gen.source.template": "szablon",
  "gen.source.records": "rekordy",
  "gen.subtitle":
    "Seria, strumień albo burst — z szablonu lub z rekordów obiektu.",
  "gen.scenario": "Scenariusz",
  "gen.source": "Źródło danych",
  "gen.count": "Liczba komunikatów (0 = bez końca)",
  "gen.interval": "Odstęp [ms]",
  "gen.burst": "Rozmiar paczki (burst)",
  "gen.object": "Klucz obiektu",
  "gen.template": "Szablon payloadu",
  "gen.hint":
    "Wartości: {{seq}}, {{now}}, {{uuid}}, {{random}}, {{record.pole}}",
  "gen.start": "Uruchom",
  "gen.stop": "Zatrzymaj",
  "gen.runs": "Ostatnie przebiegi",
  "gen.badJson": "Szablon musi być poprawnym JSON.",
  "gen.objectOf": "Obiekt kanału",
  "gen.records.all": "Wszystkie rekordy",
  "gen.records.some": "Wybrane rekordy: {{n}}",
  "gen.records.pick": "Wybierz rekordy",
  "gen.records.hint":
    "{{record}} wstawia cały rekord jako obiekt JSON (pola JSON rozpakowane, relacje z ustawień obiektu).",
});

const SCENARIOS = ["single", "series", "stream", "burst"];
const scenarioLabel = (s: string) => t(`gen.scenario.${s}`);
const SOURCES = ["template", "records"];

export type GeneratorRun = {
  id: string;
  scenario: string;
  status: string;
  sent: number;
  total: number | null;
  progress: number | null;
  error: string;
  started_at: string;
};

/** Karta generatora; `onSent` odświeża log kanału po zmianie postępu. */
export function GeneratorCard(props: {
  targetKind: "topic" | "queue";
  target: string;
  onSent?: () => void;
  /** Obiekt, dla którego kanał powstał: źródło „rekordy” bierze go bez wpisywania klucza. */
  object?: string;
}) {
  const [scenario, setScenario] = useState("series");
  const [source, setSource] = useState("template");
  const [count, setCount] = useState("10");
  const [interval, setInterval_] = useState("200");
  const [burst, setBurst] = useState("5");
  const [objectKey, setObjectKey] = useState("");
  const [templates, setTemplates] = useState<Record<string, string>>({
    template: '{\n  "seq": "{{seq}}",\n  "at": "{{now}}"\n}',
    records: props.object
      ? JSON.stringify({ event: `${props.object}.created`, object: props.object, record: "{{record}}" }, null, 2)
      : '"{{record}}"',
  });
  const template = templates[source] ?? "";
  const setTemplate = (v: string) => setTemplates((m) => ({ ...m, [source]: v }));
  const [recordIds, setRecordIds] = useState<string[]>([]);
  const [picking, setPicking] = useState(false);
  const [objectDef, setObjectDef] = useState<ObjectDef | null>(null);
  const recordsKey = props.object || objectKey.trim();
  const [runs, setRuns] = useState<GeneratorRun[]>([]);
  const [error, setError] = useState("");
  const onSent = useRef(props.onSent);
  onSent.current = props.onSent;

  const load = () =>
    void api<GeneratorRun[]>(`/api/generators?target=${props.target}`)
      .then(setRuns)
      .catch((e) => setError(apiMessage(e)));
  useEffect(load, [props.target]);
  useEffect(() => {
    setRecordIds([]);
    if (source !== "records" || !recordsKey) return setObjectDef(null);
    const id = window.setTimeout(
      () =>
        void api<ObjectDef>(`/api/objects/${recordsKey}`)
          .then(setObjectDef)
          .catch(() => setObjectDef(null)),
      props.object ? 0 : 300,
    );
    return () => window.clearTimeout(id);
  }, [source, recordsKey]);
  const running = runs.some((r) => r.status === "running");
  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(() => {
      load();
      onSent.current?.();
    }, 1000);
    return () => window.clearInterval(id);
  }, [running, props.target]);

  const start = async () => {
    let parsed: unknown = undefined;
    if (template.trim()) {
      try {
        parsed = JSON.parse(template);
      } catch {
        setError(t("gen.badJson"));
        return;
      }
    }
    try {
      await api("/api/generators", {
        method: "POST",
        json: {
          target_kind: props.targetKind,
          target: props.target,
          scenario,
          source: source,
          object: source === "records" ? recordsKey : "",
          ...(source === "records" && recordIds.length ? { record_ids: recordIds } : {}),
          ...(source === "records" && props.object && objectDef?.publish_expand?.length
            ? { expand: objectDef.publish_expand }
            : {}),
          count: Number(count || 0),
          interval_ms: Number(interval || 0),
          burst_size: Number(burst || 1),
          template: parsed,
        },
      });
      setError("");
      load();
      props.onSent?.();
    } catch (e) {
      setError(apiMessage(e));
    }
  };
  const stop = async (id: string) => {
    await api(`/api/generators/${id}/stop`, { method: "POST" }).catch((e) =>
      setError(apiMessage(e)),
    );
    load();
    props.onSent?.();
  };

  return (
    <Card title={t("gen.title")} subtitle={t("gen.subtitle")} collapsible storageKey={`channel.${props.target}.generator`}>
      <form
        className="grid gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void start();
        }}
      >
        <ChipsSelect
          label={t("gen.scenario")}
          options={SCENARIOS.map((s) => scenarioLabel(s))}
          value={scenarioLabel(scenario)}
          onSelect={(v) =>
            setScenario(
              SCENARIOS.find((s) => scenarioLabel(s) === v) ?? "single",
            )
          }
        />
        <ChipsSelect
          label={t("gen.source")}
          options={SOURCES.map((x) => t(`gen.source.${x}`))}
          value={t(`gen.source.${source}`)}
          onSelect={(v) => setSource(SOURCES.find((x) => t(`gen.source.${x}`) === v) ?? "template")}
        />
        {scenario !== "single" && (
          <div className="grid gap-2 sm:grid-cols-3">
            <Field
              label={t("gen.count")}
              value={count}
              onChange={setCount}
              number
            />
            <Field
              label={t("gen.interval")}
              value={interval}
              onChange={setInterval_}
              number
            />
            {scenario === "burst" && (
              <Field
                label={t("gen.burst")}
                value={burst}
                onChange={setBurst}
                number
              />
            )}
          </div>
        )}
        {source === "records" && (
          <div className="grid gap-2">
            {props.object ? (
              <p className="text-sm">
                <span className="text-muted">{t("gen.objectOf")}: </span>
                <span className="font-medium">{objectDef?.name || props.object}</span>
              </p>
            ) : (
              <Field label={t("gen.object")} value={objectKey} onChange={setObjectKey} />
            )}
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={recordIds.length ? "green" : "neutral"}>
                {recordIds.length
                  ? t("gen.records.some").replace("{{n}}", String(recordIds.length))
                  : t("gen.records.all")}
              </Badge>
              <Button icon="objects" disabled={!objectDef} onClick={() => setPicking(true)}>
                {t("gen.records.pick")}
              </Button>
            </div>
            <p className="text-xs text-muted">{t("gen.records.hint")}</p>
          </div>
        )}
        <Area
          label={t("gen.template")}
          value={template}
          onChange={setTemplate}
          rows={5}
        />
        <p className="text-xs text-muted">{t("gen.hint")}</p>
        {error && <p className="text-sm text-danger">{error}</p>}
        <div className="flex justify-end">
          <Button variant="primary" icon="send" type="submit">
            {t("gen.start")}
          </Button>
        </div>
      </form>
      {picking && objectDef && (
        <RecordPicker
          objectKey={objectDef.key}
          fields={objectDef.fields}
          selected={recordIds}
          onClose={() => setPicking(false)}
          onPick={(ids) => {
            setRecordIds(ids);
            setPicking(false);
          }}
        />
      )}
      {runs.length > 0 && (
        <div className="mt-3">
          <p className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">
            {t("gen.runs")}
          </p>
          <RowList>
            {runs.slice(0, 5).map((r) => (
              <Row
                key={r.id}
                title={
                  <span className="flex items-center gap-2">
                    <Badge
                      tone={
                        r.status === "running"
                          ? "green"
                          : r.status === "failed"
                            ? "rose"
                            : "neutral"
                      }
                    >
                      {r.status}
                    </Badge>
                    {scenarioLabel(r.scenario) ?? r.scenario} · {r.sent}
                    {r.total ? ` / ${r.total}` : ""}
                  </span>
                }
                subtitle={r.error || r.started_at}
                actions={
                  r.status === "running" ? (
                    <Button icon="close" onClick={() => void stop(r.id)}>
                      {t("gen.stop")}
                    </Button>
                  ) : undefined
                }
              />
            ))}
          </RowList>
        </div>
      )}
    </Card>
  );
}
