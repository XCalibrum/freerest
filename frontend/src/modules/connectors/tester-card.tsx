/** Karty „Tester” (wejście jak od A, wynik i oś kroków) i „Przebiegi” (ostatnie przebiegi, filtr „tylko błędy”). */

import { Fragment, useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { t } from "../../shared/i18n";
import { Area, Badge, Button, Card, EmptyState, ErrorNote, Row, RowList, SwitchField } from "../design_system";
import { StepsView, type Step } from "./steps";
import { type Connector } from "./types";

type TestOut = { status: number; body: unknown; outcome: string; steps: Step[] };
type Run = { id: string; started_at: string; status: string; outcome: string; http_status: number; duration_ms: number; source: string; steps: Step[] };

function parse(text: string): unknown {
  return text.trim() ? JSON.parse(text) : undefined;
}

export function TesterCard(props: { conn: Connector; opId: string; sample?: unknown; onRan: () => void }) {
  const [body, setBody] = useState(props.sample === undefined || props.sample === null ? "{}" : JSON.stringify(props.sample, null, 2));
  const [headers, setHeaders] = useState("{}");
  const [path, setPath] = useState("{}");
  const [out, setOut] = useState<TestOut | null>(null);
  const [error, setError] = useState("");
  const send = async () => {
    let json: Record<string, unknown>;
    try {
      json = { body: parse(body), header: parse(headers) ?? {}, path: parse(path) ?? {} };
    } catch {
      setError(t("conn.badJson"));
      return;
    }
    try {
      setOut(await api<TestOut>(`/api/connectors/${props.conn.slug}/test/${props.opId}`, { method: "POST", json }));
      setError("");
      props.onRan();
    } catch (e) {
      setError(apiMessage(e));
    }
  };
  return (
    <Card title={t("conn.tester")} collapsible storageKey="conn.route.tester">
      <div className="grid gap-3">
        <div className="grid gap-3 lg:grid-cols-3">
          <Area label={t("conn.test.body")} value={body} onChange={setBody} rows={6} />
          <Area label={t("conn.test.headers")} value={headers} onChange={setHeaders} rows={6} />
          <Area label={t("conn.test.path")} value={path} onChange={setPath} rows={6} />
        </div>
        <div>
          <Button variant="primary" icon="send" onClick={() => void send()}>
            {t("conn.test.send")}
          </Button>
        </div>
        {error && <ErrorNote label={error} />}
        {out && (
          <div className="grid gap-2">
            <div className="flex items-center gap-2 text-sm">
              <Badge tone={out.outcome === "ok" ? "green" : "rose"}>{`HTTP ${out.status}`}</Badge>
              <span className="text-xs text-muted">{out.outcome}</span>
            </div>
            <StepsView steps={out.steps} />
          </div>
        )}
      </div>
    </Card>
  );
}

export function RunsCard(props: { conn: Connector; opId: string; refresh: number }) {
  const [runs, setRuns] = useState<Run[]>([]);
  const [onlyErrors, setOnlyErrors] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    void api<Run[]>(`/api/connectors/${props.conn.slug}/runs?only_errors=${onlyErrors}&operation=${props.opId}`)
      .then((list) => {
        setRuns(list);
        setError("");
      })
      .catch((e: unknown) => setError(apiMessage(e)));
  }, [props.conn.slug, props.opId, onlyErrors, props.refresh]);
  return (
    <Card title={t("conn.runs")} count={runs.length} noPadding collapsible storageKey="conn.route.runs">
      <div className="flex items-center justify-between gap-2 px-3 pt-3">
        <SwitchField label={t("conn.runs.onlyErrors")} checked={onlyErrors} onChange={setOnlyErrors} />
      </div>
      {error && (
        <div className="p-3">
          <ErrorNote label={error} />
        </div>
      )}
      {runs.length === 0 ? (
        <div className="p-3">
          <EmptyState label={t("conn.runs.empty")} />
        </div>
      ) : (
        <RowList>
          {runs.map((r) => (
            <Fragment key={r.id}>
              <Row
                title={`${new Date(r.started_at).toLocaleString()} · HTTP ${r.http_status}`}
                subtitle={`${r.source} · ${r.outcome} · ${r.duration_ms} ms`}
                badge={r.status === "ok" ? "ok" : t("conn.runs.error")}
                onClick={() => setOpen(open === r.id ? null : r.id)}
              />
              {open === r.id && (
                <li className="px-4 pb-3">
                  <StepsView steps={r.steps} />
                </li>
              )}
            </Fragment>
          ))}
        </RowList>
      )}
    </Card>
  );
}
