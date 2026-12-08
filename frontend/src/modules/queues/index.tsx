/** queues: kolejka RabbitMQ jako kanał systemu — wysyłka z właściwościami AMQP, log ze stanem
 * dostarczenia, konfiguracja jak w Rabbit, bindingi, konsumenci, DLQ (replay, purge), stan i generator. */

import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, apiMessage } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorNote,
  LinkButton,
  Page,
  Pager,
  Row,
  RowList,
  TextField,
} from "../design_system";
import { ChannelAccessCard, ChannelHealthCard, StateBadge, type ChannelHealth } from "../channels";
import { ChannelListPage } from "../channels/list";
import { GeneratorCard } from "../generators";
import type { SystemDef } from "../systems";
import {
  BindingsCard,
  QueueBrokerCard,
  QueueStatsCard,
  type Binding,
  type QueueArgs,
  type QueueStats,
} from "./broker-card";
import { SendCard } from "./send-card";

registerMessages({
  "q.deliveries": "dostarczeń",
  "q.from": "z",
  "q.name": "Nazwa wyświetlana",
  "q.description": "Opis",
  "q.message": "Wiadomość JSON",
  "q.send": "Wyślij",
  "q.sendTitle": "Wysyłka ręczna",
  "q.log": "Wiadomości",
  "q.settings": "Ustawienia",
  "q.delete": "Usuń kolejkę",
  "q.readonly": "tylko podgląd",
  "q.badJson": "Wiadomość musi być poprawnym JSON.",
  "q.ownerHint": "Kolejka jest kanałem tego systemu. Istnieje razem z nim.",
  "q.headers": "Nagłówki JSON",
  "q.priority": "priority",
  "q.correlation": "correlation-id",
  "q.replyTo": "reply-to",
  "q.expiration": "TTL komunikatu [ms]",
  "q.dlqOf": "DLQ kolejki",
  "q.replayAll": "Wyślij wszystkie ponownie",
  "q.replay": "Ponów",
  "q.purge": "Wyczyść gotowe",
});

/** Ile rekordów na stronie listy. */
const PAGE_SIZE = 50;

export type QueueItem = {
  id: string;
  slug: string;
  name: string;
  description: string;
  system: string;
  channel: string;
  exchange: string;
  routing_key: string;
  durable: boolean;
  queue_type?: string;
  exclusive?: boolean;
  auto_delete?: boolean;
  arguments?: QueueArgs;
  config?: ChannelHealth;
  dead_letter_of?: string;
  managed_object?: string;
  readonly?: boolean;
};
export type QueueMessageItem = {
  id: string;
  queue: string;
  payload: Record<string, unknown>;
  delivered_at: string;
  source: string;
  state?: string;
  routing_key?: string;
  priority?: number;
  delivery_count?: number;
  headers?: Record<string, unknown>;
};

function describe(m: QueueMessageItem): string {
  const death = (m.headers?.["x-death"] as { reason: string; queue: string }[] | undefined)?.[0];
  const parts = [
    m.state ?? "ready",
    m.routing_key ? `rk ${m.routing_key}` : "",
    m.priority ? `prio ${m.priority}` : "",
    m.delivery_count ? `${t("q.deliveries")} ${m.delivery_count}` : "",
    death ? `x-death: ${death.reason} ${t("q.from")} ${death.queue}` : "",
    m.delivered_at,
    m.source,
  ];
  return parts.filter(Boolean).join(" · ");
}

/** Lista wszystkich kolejek (menu Kolejki), także bez systemu i założonych klientem AMQP. */
export function QueuesListPage() {
  return <ChannelListPage endpoint="/api/queues" base="/kolejki" icon="queues" />;
}

/** Ekran kolejki na trasie /systemy/:sysSlug/kolejki/:queueSlug albo /kolejki/:queueSlug (z menu Kolejki). */
export function QueueDetailPage() {
  const { sysSlug, queueSlug } = useParams();
  const base = sysSlug ? `/systemy/${sysSlug}/kolejki` : "/kolejki";
  const navigate = useNavigate();
  const [system, setSystem] = useState<SystemDef | null>(null);
  const [queue, setQueue] = useState<QueueItem | null>(null);
  const [messages, setMessages] = useState<QueueMessageItem[]>([]);
  const [page, setPage] = useState(0);
  const [total, setTotal] = useState(0);
  const [bindings, setBindings] = useState<Binding[]>([]);
  const [stats, setStats] = useState<QueueStats | null>(null);
  const [error, setError] = useState("");
  const fail = (e: unknown) => setError(apiMessage(e));
  // strona logu: po purge/replay może zniknąć — wtedy cofamy się na ostatnią istniejącą
  const showPage = (at: number) => {
    if (!queueSlug) return;
    void api<{ total: number }>(`/api/queues/${queueSlug}/messages/count`)
      .catch(() => null)
      .then((c) => {
        const all = c?.total ?? 0;
        const p = Math.min(Math.max(at, 0), Math.max(0, Math.ceil(all / PAGE_SIZE) - 1));
        setTotal(all);
        setPage(p);
        return api<QueueMessageItem[]>(`/api/queues/${queueSlug}/messages?limit=${PAGE_SIZE}&offset=${p * PAGE_SIZE}`).then(setMessages);
      })
      .catch(fail);
  };
  const loadLog = () => refreshLog(page);
  const refreshLog = (at: number) => {
    if (!queueSlug) return;
    showPage(at);
    void api<QueueStats>(`/api/queues/${queueSlug}/stats`)
      .then((s) => setStats(s && Array.isArray(s.consumers) ? s : null))
      .catch(() => setStats(null));
    void api<Binding[]>(`/api/queues/${queueSlug}/bindings`)
      .then((b) => setBindings(Array.isArray(b) ? b : []))
      .catch(() => setBindings([]));
  };
  const load = () => {
    if (!queueSlug) return;
    if (sysSlug) void api<SystemDef>(`/api/systems/${sysSlug}`).then(setSystem).catch(fail);
    void api<QueueItem[]>(sysSlug ? `/api/queues?system=${sysSlug}` : "/api/queues")
      .then((list) => setQueue(list.find((q) => q.slug === queueSlug) ?? null))
      .catch(fail);
    refreshLog(0);
  };
  useEffect(load, [sysSlug, queueSlug]);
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
  const patch = async (body: Partial<QueueItem>) => {
    const out = queue && (await call(`/api/queues/${queue.id}`, { method: "PUT", json: body }));
    if (out) setQueue(out as QueueItem);
  };
  const configure = async (body: Record<string, unknown>) => {
    const out = await call(`/api/queues/${queueSlug}/config`, { method: "PUT", json: body });
    if (out) setQueue(out as QueueItem);
    loadLog();
  };
  const addBinding = async (b: {
    exchange: string;
    type: string;
    routing_key: string;
    arguments: Record<string, unknown>;
  }) => {
    const known = await api<{ name: string }[]>("/api/exchanges").catch(() => []);
    if (!Array.isArray(known) || !known.some((e) => e.name === b.exchange)) {
      const ok = await call("/api/exchanges", {
        method: "POST",
        json: { name: b.exchange, type: b.type, system: sysSlug },
      });
      if (!ok) return;
    }
    await call(`/api/exchanges/${b.exchange}/bindings`, {
      method: "POST",
      json: { queue: queueSlug, routing_key: b.routing_key, arguments: b.arguments },
    });
    loadLog();
  };
  const isDlq = Boolean(queue?.dead_letter_of);
  const readonly = Boolean(queue?.readonly);
  return (
    <Page
      title={queue?.name || queueSlug}
      subtitle={queue?.description || queueSlug}
      crumbs={[
        ...(sysSlug
          ? [
              { label: t("nav.systems"), to: "/systemy" },
              ...(system ? [{ label: system.name, to: `/systemy/${system.slug}` }] : []),
            ]
          : [{ label: t("nav.queues"), to: "/kolejki" }]),
        { label: queue?.name || (queueSlug ?? "") },
      ]}
      actions={
        <div className="flex items-center gap-2">
          {queue?.config && <StateBadge state={queue.config.state} />}
          {readonly && <Badge>{t("q.readonly")}</Badge>}
          {isDlq && (
            <LinkButton to={`${base}/${queue?.dead_letter_of}`} icon="queues">
              {t("q.dlqOf")} {queue?.dead_letter_of}
            </LinkButton>
          )}
          {readonly && queue?.managed_object && sysSlug && (
            <LinkButton to={`/systemy/${sysSlug}/obiekty/${queue.managed_object}`} icon="objects">
              {queue.managed_object}
            </LinkButton>
          )}
          {queue && <Badge tone="amber">{queue.channel}</Badge>}
          {queue && !readonly && (
            <Button
              variant="danger"
              onClick={() =>
                void api(`/api/queues/${queue.id}`, { method: "DELETE" })
                  .then(() => navigate(sysSlug ? `/systemy/${sysSlug}` : "/kolejki"))
                  .catch(fail)
              }
            >
              {t("q.delete")}
            </Button>
          )}
        </div>
      }
    >
      {error && <ErrorNote label={error} onRetry={load} />}
      <div className="grid gap-4">
        {queueSlug && <ChannelAccessCard kind="rabbit" slug={queueSlug} />}
        {queue && (
          <Card title={t("q.settings")} subtitle={t("q.ownerHint")} collapsible storageKey={`queue.${queueSlug}.settings`}>
            <div className="grid gap-2">
              <TextField label={t("q.name")} value={queue.name} disabled={readonly} onCommit={(v) => void patch({ name: v })} />
              <TextField
                label={t("q.description")}
                value={queue.description}
                disabled={readonly}
                onCommit={(v) => void patch({ description: v })}
              />
            </div>
          </Card>
        )}
        {queue && (
          <QueueBrokerCard
            queueType={queue.queue_type ?? "classic"}
            durable={queue.durable}
            exclusive={Boolean(queue.exclusive)}
            autoDelete={Boolean(queue.auto_delete)}
            args={queue.arguments ?? {}}
            isDeadLetter={isDlq}
            onChange={(p) => void configure(p)}
            onCreateDlq={() => void call(`/api/queues/${queue.slug}/dlq`, { method: "POST" }).then(load)}
          />
        )}
        <BindingsCard
          bindings={bindings}
          readonly={readonly}
          onAdd={(b) => void addBinding(b)}
          onDelete={(id) => void call(`/api/exchanges/bindings/${id}`, { method: "DELETE" }).then(loadLog)}
        />
        {queue?.config && !isDlq && <ChannelHealthCard value={queue.config} onChange={(p) => void configure(p)} />}
        <SendCard
          onSend={async (body) => {
            const out = await call(`/api/queues/${queueSlug}/messages`, { method: "POST", json: body });
            if (out) loadLog();
            return Boolean(out);
          }}
          onBadJson={() => setError(t("q.badJson"))}
        />
        {queue && !isDlq && <GeneratorCard targetKind="queue" target={queue.slug} object={queue.managed_object || undefined} onSent={loadLog} />}
        <QueueStatsCard stats={stats} />
        <Card
          title={t("q.log")}
          count={total}
          collapsible
          storageKey={`queue.${queueSlug}.log`}
          noPadding
          actions={
            <>
              {isDlq && (
                <Button
                  icon="send"
                  onClick={() =>
                    void call(`/api/queues/${queueSlug}/replay`, { method: "POST", json: {} }).then(loadLog)
                  }
                >
                  {t("q.replayAll")}
                </Button>
              )}
              <Button
                variant="ghost"
                icon="trash"
                onClick={() => void call(`/api/queues/${queueSlug}/messages`, { method: "DELETE" }).then(loadLog)}
              >
                {t("q.purge")}
              </Button>
            </>
          }
        >
          {messages.length === 0 ? (
            <EmptyState label={t("common.empty")} icon="queues" />
          ) : (
            <RowList>
              {messages.map((m) => (
                <Row
                  key={m.id}
                  title={<code className="break-all">{JSON.stringify(m.payload)}</code>}
                  subtitle={describe(m)}
                  actions={
                    isDlq && (m.state === "ready" || m.state === "unacked") ? (
                      <Button
                        onClick={() =>
                          void call(`/api/queues/${queueSlug}/replay`, {
                            method: "POST",
                            json: { ids: [m.id] },
                          }).then(loadLog)
                        }
                      >
                        {t("q.replay")}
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
