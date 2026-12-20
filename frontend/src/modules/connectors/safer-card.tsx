/** „Safer” łącznika: ustawienia odkładania komunikatów z tematu/kolejki, gdy system docelowy jest niedostępny,
 * i lista odłożonych komunikatów (czekające na ponowienie oraz wyczerpane, do ręcznej decyzji). */

import { useCallback, useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { t } from "../../shared/i18n";
import { Badge, Button, Card, ConfirmDialog, ErrorNote, Row, RowList, SwitchField, TextField } from "../design_system";
import type { Connector, SaferEntry } from "./types";
import "./messages";

const REFRESH_MS = 5000;

/** Przyczyna ostatniej próby: rodzaj wyniku (`connection`, `timeout`) w języku interfejsu (opis z serwera jest po polsku). */
function reason(lastError: string): string {
  const outcome = lastError.split(":")[0].trim();
  return outcome === "connection" || outcome === "timeout" ? t(`conn.err.default.${outcome}`) : lastError;
}

function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString() : "";
}

export function SaferCard(props: { conn: Connector; onPatch: (body: Record<string, unknown>) => Promise<string> }) {
  const { conn } = props;
  const [entries, setEntries] = useState<SaferEntry[]>([]);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState<SaferEntry | null>(null);
  const [clearing, setClearing] = useState(false);
  const base = `/api/connectors/${conn.slug}/safer`;
  const load = useCallback(
    () =>
      void api<SaferEntry[]>(base)
        .then(setEntries)
        .catch((e: unknown) => setError(apiMessage(e))),
    [base],
  );
  useEffect(() => {
    load();
    const timer = setInterval(load, REFRESH_MS);
    return () => clearInterval(timer);
  }, [load]);

  const save = (patch: Partial<Connector["safer"]>) => void props.onPatch({ safer: { ...conn.safer, ...patch } }).then(setError);
  const act = async (run: () => Promise<unknown>) => {
    try {
      await run();
      setError("");
    } catch (e) {
      setError(apiMessage(e));
    }
    load();
  };
  const failed = entries.filter((e) => e.state === "failed").length;

  return (
    <Card
      title={t("safer.title")}
      count={entries.length}
      tone={failed > 0 ? "rose" : undefined}
      subtitle={t("safer.hint")}
      collapsible
      storageKey={`conn-safer-${conn.slug}`}
    >
      <div className="grid gap-4">
        {error && <ErrorNote label={error} />}
        <div className="grid gap-3 sm:grid-cols-3">
          <SwitchField label={t("safer.enabled")} checked={conn.safer.enabled} onChange={(enabled) => save({ enabled })} />
          <TextField
            label={t("safer.interval")}
            number
            value={String(conn.safer.retry_interval_s)}
            onCommit={(v) => save({ retry_interval_s: Number(v) })}
          />
          <TextField
            label={t("safer.attempts")}
            number
            value={String(conn.safer.max_attempts)}
            onCommit={(v) => save({ max_attempts: Number(v) })}
          />
        </div>
        {failed > 0 && <ErrorNote label={t("safer.failedNote").replace("{n}", String(failed))} />}
        {entries.length === 0 ? (
          <p className="text-sm text-muted">{t("safer.empty")}</p>
        ) : (
          <>
            <RowList>
              {entries.map((e) => (
                <Row
                  key={e.id}
                  title={
                    <span className="flex items-center gap-2">
                      <Badge tone={e.state === "failed" ? "rose" : "amber"}>{t(`safer.state.${e.state}`)}</Badge>
                      <span>{e.channel}</span>
                      {e.correlation_id && <span className="font-mono text-xs text-muted">{e.correlation_id}</span>}
                    </span>
                  }
                  subtitle={[
                    `${t("safer.attemptsDone")}: ${e.attempts}`,
                    e.next_attempt_at ? `${t("safer.next")}: ${when(e.next_attempt_at)}` : "",
                    `${t("safer.since")}: ${when(e.created_at)}`,
                    reason(e.last_error),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                  actions={
                    <>
                      <Button icon="send" onClick={() => void act(() => api(`${base}/${e.id}/retry`, { method: "POST" }))}>
                        {t("safer.retry")}
                      </Button>
                      <Button icon="trash" variant="ghost" ariaLabel={t("safer.delete")} onClick={() => setDeleting(e)}>
                        {t("safer.delete")}
                      </Button>
                    </>
                  }
                />
              ))}
            </RowList>
            {failed > 0 && (
              <div>
                <Button icon="trash" variant="ghost" onClick={() => setClearing(true)}>
                  {t("safer.clearFailed")}
                </Button>
              </div>
            )}
          </>
        )}
      </div>
      {deleting && (
        <ConfirmDialog
          title={t("safer.deleteTitle")}
          message={t("safer.deleteMessage")}
          onConfirm={() => {
            const id = deleting.id;
            setDeleting(null);
            void act(() => api(`${base}/${id}`, { method: "DELETE" }));
          }}
          onCancel={() => setDeleting(null)}
        />
      )}
      {clearing && (
        <ConfirmDialog
          title={t("safer.clearTitle")}
          message={t("safer.deleteMessage")}
          onConfirm={() => {
            setClearing(false);
            void act(() => api(`${base}?state=failed`, { method: "DELETE" }));
          }}
          onCancel={() => setClearing(false)}
        />
      )}
    </Card>
  );
}
