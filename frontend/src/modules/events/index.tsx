/** events: temat Kafki jako kanał systemu — publikacja z kluczem i nagłówkami, log z partycją
 * i offsetem, konfiguracja jak w Kafce, grupy konsumentów, DLT (replay, purge), stan i generator. */

import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, apiMessage } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import {
  Area,
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorNote,
  Field,
  LinkButton,
  Page,
  Pager,
  Row,
  RowList,
  TextField,
} from "../design_system";
import { ChannelAccessCard, ChannelHealthCard, StateBadge, parseJson } from "../channels";
import { ChannelListPage } from "../channels/list";
import { GeneratorCard } from "../generators";
import type { SystemDef } from "../systems";
import {
  ConsumerGroupsCard,
  TopicConfigCard,
  type ConsumerGroup,
  type TopicConfig,
} from "./config-card";

registerMessages({
  "ev.hasHeaders": "nagłówki",
  "ev.name": "Nazwa wyświetlana",
  "ev.payload": "Payload JSON",
  "ev.key": "Klucz (partycjonowanie)",
  "ev.keyIs": "klucz",
  "ev.held": "wstrzymany",
  "ev.headers": "Nagłówki JSON",
  "ev.publish": "Opublikuj",
  "ev.publishTitle": "Publikacja ręczna",
  "ev.log": "Rekordy",
  "ev.badJson": "Payload musi być poprawnym JSON.",
  "ev.settings": "Ustawienia",
  "ev.readonly": "tylko podgląd",
  "ev.ownerHint": "Temat jest kanałem tego systemu. Istnieje razem z nim.",
  "ev.dlqOf": "DLT tematu",
  "ev.delete": "Usuń temat",
  "ev.replayAll": "Wyślij wszystkie ponownie",
  "ev.replay": "Ponów",
  "ev.purge": "Wyczyść log",
  "ev.connect": "Jak się podłączyć",
});

/** Ile rekordów na stronie listy. */
const PAGE_SIZE = 50;

export type Topic = {
  id: string;
  slug: string;
  name: string;
  system: string;
  channel: string;
  managed_object?: string;
  readonly?: boolean;
  config?: TopicConfig;
  dead_letter_of?: string;
};
type EventEntry = {
  id: string;
  topic: string;
  payload: Record<string, unknown>;
  occurred_at: string;
  source: string;
  key?: string | null;
  headers?: Record<string, string>;
  partition?: number;
  offset?: number;
  status?: string;
};

function describe(ev: EventEntry): string {
  const where = ev.status === "held" ? t("ev.held") : `p${ev.partition ?? 0}@${ev.offset ?? 0}`;
  const key = ev.key ? ` · ${t("ev.keyIs")} ${ev.key}` : "";
  const reason = ev.headers?.["kafka_dlt-exception-message"];
  return `${where}${key} · ${ev.occurred_at} · ${ev.source}${reason ? ` · ${reason}` : ""}`;
}

/** Lista wszystkich tematów (menu Tematy), także bez systemu i założonych klientem Kafki. */
export function TopicsListPage() {
  return <ChannelListPage endpoint="/api/topics" base="/tematy" icon="events" />;
}

/** Ekran tematu na trasie /systemy/:sysSlug/eventy/:topicSlug albo /tematy/:topicSlug (z menu Tematy). */
export function EventDetailPage() {
  const { sysSlug, topicSlug } = useParams();
  const base = sysSlug ? `/systemy/${sysSlug}/eventy` : "/tematy";
  const navigate = useNavigate();
  const [system, setSystem] = useState<SystemDef | null>(null);
  const [topic, setTopic] = useState<Topic | null>(null);
  const [events, setEvents] = useState<EventEntry[]>([]);
  const [page, setPage] = useState(0);
  const [total, setTotal] = useState(0);
  const [groups, setGroups] = useState<ConsumerGroup[]>([]);
  const [payload, setPayload] = useState("");
  const [key, setKey] = useState("");
  const [headers, setHeaders] = useState("");
  const [error, setError] = useState("");
  const fail = (e: unknown) => setError(apiMessage(e));
  // strona logu: po purge/replay może zniknąć — wtedy cofamy się na ostatnią istniejącą
  const showPage = (at: number) => {
    if (!topicSlug) return;
    void api<{ total: number }>(`/api/topics/${topicSlug}/events/count`)
      .catch(() => null)
      .then((c) => {
        const all = c?.total ?? 0;
        const p = Math.min(Math.max(at, 0), Math.max(0, Math.ceil(all / PAGE_SIZE) - 1));
        setTotal(all);
        setPage(p);
        return api<EventEntry[]>(`/api/topics/${topicSlug}/events?limit=${PAGE_SIZE}&offset=${p * PAGE_SIZE}`).then(setEvents);
      })
      .catch(fail);
  };
  const loadLog = () => refreshLog(page);
  const refreshLog = (at: number) => {
    if (!topicSlug) return;
    showPage(at);
    void api<ConsumerGroup[]>(`/api/topics/${topicSlug}/groups`)
      .then((g) => setGroups(Array.isArray(g) ? g : []))
      .catch(() => setGroups([]));
  };
  const load = () => {
    if (!topicSlug) return;
    if (sysSlug) void api<SystemDef>(`/api/systems/${sysSlug}`).then(setSystem).catch(fail);
    void api<Topic[]>(sysSlug ? `/api/topics?system=${sysSlug}` : "/api/topics")
      .then((l) => setTopic(l.find((x) => x.slug === topicSlug) ?? null))
      .catch(fail);
    refreshLog(0);
  };
  useEffect(load, [sysSlug, topicSlug]);
  const call = async (path: string, init: { method: string; json?: unknown }) => {
    try {
      const out = await api<unknown>(path, init);
      setError("");
      return out;
    } catch (e) {
      fail(e);
      return null;
    }
  };
  const patch = async (body: Partial<Topic>) => {
    const out = await call(`/api/topics/${topicSlug}`, { method: "PUT", json: body });
    if (out) setTopic(out as Topic);
  };
  const configure = async (body: Partial<TopicConfig>) => {
    const out = await call(`/api/topics/${topicSlug}/config`, { method: "PUT", json: body });
    if (out) setTopic(out as Topic);
    loadLog();
  };
  // zły JSON to zły JSON, a nie błąd serwera — stąd osobne sprawdzenie
  const publish = async () => {
    const parsed = parseJson<Record<string, unknown>>(payload, {});
    const hdrs = parseJson<Record<string, string>>(headers, {});
    if (parsed === null || hdrs === null) {
      setError(t("ev.badJson"));
      return;
    }
    const out = await call(`/api/topics/${topicSlug}/publish`, {
      method: "POST",
      json: { payload: parsed, ...(key ? { key } : {}), ...(headers ? { headers: hdrs } : {}) },
    });
    if (out) {
      setPayload("");
      loadLog();
    }
  };
  const isDlt = Boolean(topic?.dead_letter_of);
  return (
    <Page
      title={topic?.name || topicSlug}
      subtitle={topicSlug}
      crumbs={[
        ...(sysSlug
          ? [
              { label: t("nav.systems"), to: "/systemy" },
              ...(system ? [{ label: system.name, to: `/systemy/${system.slug}` }] : []),
            ]
          : [{ label: t("nav.topics"), to: "/tematy" }]),
        { label: topic?.name || (topicSlug ?? "") },
      ]}
      actions={
        <div className="flex items-center gap-2">
          {topic?.config && <StateBadge state={topic.config.state} />}
          {topic?.readonly && <Badge>{t("ev.readonly")}</Badge>}
          {isDlt && (
            <LinkButton to={`${base}/${topic?.dead_letter_of}`} icon="events">
              {t("ev.dlqOf")} {topic?.dead_letter_of}
            </LinkButton>
          )}
          {topic?.managed_object && sysSlug && (
            <LinkButton to={`/systemy/${sysSlug}/obiekty/${topic.managed_object}`} icon="objects">
              {topic.managed_object}
            </LinkButton>
          )}
          {topic && !topic.readonly && (
            <Button
              variant="danger"
              onClick={() =>
                void api(`/api/topics/${topicSlug}`, { method: "DELETE" })
                  .then(() => navigate(sysSlug ? `/systemy/${sysSlug}` : "/tematy"))
                  .catch(fail)
              }
            >
              {t("ev.delete")}
            </Button>
          )}
        </div>
      }
    >
      {error && <ErrorNote label={error} onRetry={load} />}
      <div className="grid gap-4">
        {topicSlug && <ChannelAccessCard kind="kafka" slug={topicSlug} />}
        {topic && (
          <Card title={t("ev.settings")} subtitle={topic.system ? t("ev.ownerHint") : undefined} collapsible storageKey={`topic.${topicSlug}.settings`}>
            <TextField
              label={t("ev.name")}
              value={topic.name}
              disabled={Boolean(topic.readonly)}
              onCommit={(v) => void patch({ name: v })}
            />
          </Card>
        )}
        {topic?.config && (
          <TopicConfigCard config={topic.config} isDeadLetter={isDlt} onChange={(p) => void configure(p)} />
        )}
        {topic?.config && !isDlt && (
          <ChannelHealthCard
            value={{ state: topic.config.state, reject: topic.config.reject }}
            onChange={(p) => void configure(p as Partial<TopicConfig>)}
          />
        )}
        <Card title={t("ev.publishTitle")} collapsible storageKey={`topic.${topicSlug}.publish`}>
          <form
            className="grid gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              void publish();
            }}
          >
            <Area label={t("ev.payload")} value={payload} onChange={setPayload} rows={6} />
            <div className="grid gap-2 sm:grid-cols-2">
              <Field label={t("ev.key")} value={key} onChange={setKey} />
              <Field label={t("ev.headers")} value={headers} onChange={setHeaders} placeholder='{"trace-id": "abc"}' />
            </div>
            <div className="flex justify-end">
              <Button variant="primary" icon="send" type="submit">
                {t("ev.publish")}
              </Button>
            </div>
          </form>
        </Card>
        {topicSlug && !isDlt && <GeneratorCard targetKind="topic" target={topicSlug} object={topic?.managed_object || undefined} onSent={loadLog} />}
        <ConsumerGroupsCard
          groups={groups}
          onReset={(group, to) =>
            void call(`/api/topics/${topicSlug}/groups/${group}/reset`, {
              method: "POST",
              json: { to },
            }).then(loadLog)
          }
        />
        <Card
          title={t("ev.log")}
          count={total}
          collapsible
          storageKey={`topic.${topicSlug}.log`}
          noPadding
          actions={
            <>
              {isDlt && (
                <Button
                  icon="send"
                  onClick={() =>
                    void call(`/api/topics/${topicSlug}/replay`, { method: "POST", json: {} }).then(
                      loadLog,
                    )
                  }
                >
                  {t("ev.replayAll")}
                </Button>
              )}
              <Button
                variant="ghost"
                icon="trash"
                onClick={() =>
                  void call(`/api/topics/${topicSlug}/events`, { method: "DELETE" }).then(loadLog)
                }
              >
                {t("ev.purge")}
              </Button>
            </>
          }
        >
          {events.length === 0 ? (
            <EmptyState label={t("common.empty")} icon="events" />
          ) : (
            <RowList>
              {events.map((ev) => (
                <Row
                  key={ev.id}
                  title={<code className="break-all">{JSON.stringify(ev.payload)}</code>}
                  subtitle={describe(ev)}
                  badge={ev.headers && Object.keys(ev.headers).length ? t("ev.hasHeaders") : undefined}
                  actions={
                    isDlt ? (
                      <Button
                        onClick={() =>
                          void call(`/api/topics/${topicSlug}/replay`, {
                            method: "POST",
                            json: { ids: [ev.id] },
                          }).then(loadLog)
                        }
                      >
                        {t("ev.replay")}
                      </Button>
                    ) : undefined
                  }
                />
              ))}
            </RowList>
          )}
          <Pager page={page} pageSize={PAGE_SIZE} total={total} onPage={showPage} />
        </Card>
      </div>
    </Page>
  );
}
