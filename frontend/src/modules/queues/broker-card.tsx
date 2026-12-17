/** Kolejka (W7): argumenty x-*, bindingi exchange → kolejka, stan i konsumenci. */

import { useState } from "react";
import { useParams } from "react-router-dom";
import { registerMessages, t } from "../../shared/i18n";
import {
  Badge,
  Button,
  Card,
  ChipsSelect,
  EmptyState,
  Field,
  IconButton,
  InfoTooltip,
  Row,
  RowList,
  SwitchField,
  TextField,
} from "../design_system";
import { parseJson } from "../channels";

registerMessages({
  "qb.title": "Konfiguracja kolejki",
  "qb.hint": "Argumenty deklaracji kolejki — tak samo widzą je klienci AMQP podłączeni do freerest.",
  "qb.info": "Wyjaśnienie parametrów",
  "qb.i.durable": "Kolejka i jej wiadomości przetrwają restart serwera.",
  "qb.i.exclusive": "Kolejka jest widoczna tylko dla połączenia, które ją utworzyło, i znika po jego zamknięciu.",
  "qb.i.autoDelete": "Kolejka znika, gdy odłączy się ostatni konsument.",
  "qb.i.ttl": "Jak długo wiadomość może czekać w kolejce, w milisekundach. Potem przepada.",
  "qb.i.maxLength": "Ile wiadomości mieści kolejka. Po przekroczeniu starzeją się według reguły overflow.",
  "qb.i.overflow": "drop-head: wyrzuca najstarsze wiadomości. reject-publish: odrzuca nadawanie. reject-publish-dlx: wysyła nadmiar do DLX.",
  "qb.i.maxPriority": "Do ilu poziomów wiadomości sortuje się po pilności.",
  "qb.i.deliveryLimit": "Ile razy wiadomość jest ponownie dostarczana, zanim trafi do DLX (kolejki quorum).",
  "qb.i.dlx": "Exchange, do którego lecą wiadomości po przekroczeniu limitu dostaw.",
  "qb.i.dlrk": "Klucz routingu nadawany wiadomościom wysyłanym do DLX.",
  "qb.type": "Typ (ustalany przy tworzeniu)",
  "qb.durable": "durable",
  "qb.exclusive": "exclusive",
  "qb.autoDelete": "auto-delete",
  "qb.ttl": "x-message-ttl [ms]",
  "qb.maxLength": "x-max-length",
  "qb.overflow": "x-overflow",
  "qb.maxPriority": "x-max-priority",
  "qb.deliveryLimit": "x-delivery-limit (quorum)",
  "qb.dlx": "x-dead-letter-exchange",
  "qb.dlrk": "x-dead-letter-routing-key",
  "qb.createDlq": "Utwórz DLQ",
  "qb.createDlqHint": "Tworzy exchange {kolejka}.dlx i kolejkę {kolejka}.dlq z bindingiem.",
  "bd.title": "Bindingi",
  "bd.hint": "Exchange → ta kolejka: klucz routingu (direct/topic) albo nagłówki (headers).",
  "bd.info": "Wyjaśnienie parametrów",
  "bd.i.exchange": "Skąd wiadomości płyną do tej kolejki. Nadawca publikuje na exchange, a exchange rozsyła je do kolejek według bindingów.",
  "bd.i.type": "direct: klucz routingu musi się zgadzać dokładnie. topic: to wzorzec, np. klienty.*.pl. fanout: wiadomość idzie do każdej skrzyńkowanej kolejki, bez patrzenia na klucz. headers: porównywane są nagłówki wiadomości, nie klucz.",
  "bd.i.key": "Klucz routingu, z jakim wysyłana jest wiadomość. Trafia do tej kolejki, jeśli pasuje do bindingu: direct — dokładnie, topic — do wzorca.",
  "bd.i.args": "Które nagłówki wiadomości muszą się zgadzać, przy typie headers. x-match: all (wszystkie pary) albo any (wystarczy jedna).",
  "bd.exchange": "Exchange",
  "bd.type": "Typ exchange",
  "bd.key": "Klucz routingu",
  "bd.args": "Argumenty nagłówków JSON",
  "bd.add": "Dodaj binding",
  "qs.title": "Stan kolejki i konsumenci",
  "qs.ready": "gotowe",
  "qs.unacked": "niepotwierdzone",
  "qs.held": "wstrzymane",
  "qs.dead": "martwe",
  "qs.delivered": "dostarczone",
});

export type QueueArgs = Record<string, string | number>;
export type Binding = {
  id: string;
  exchange: string;
  queue: string;
  routing_key: string;
  arguments: Record<string, unknown>;
};
export type QueueStats = {
  ready: number;
  unacked: number;
  held: number;
  dead: number;
  consumers: {
    tag: string;
    client: string;
    prefetch: number;
    delivered: number;
    unacked: number;
    last_seen: string;
  }[];
};

export function QueueBrokerCard(props: {
  queueType: string;
  durable: boolean;
  exclusive: boolean;
  autoDelete: boolean;
  args: QueueArgs;
  isDeadLetter: boolean;
  onChange: (patch: Record<string, unknown>) => void;
  onCreateDlq: () => void;
}) {
  const { queueSlug } = useParams();
  const a = props.args;
  const setArg = (key: string) => (v: string) => {
    const next: QueueArgs = { ...a };
    if (v === "") delete next[key];
    else next[key] = /^\d+$/.test(v) ? Number(v) : v;
    props.onChange({ arguments: next });
  };
  const val = (key: string) => (a[key] === undefined ? "" : String(a[key]));
  const quorum = props.queueType === "quorum";
  const info = (
    <InfoTooltip
      ariaLabel={t("qb.info")}
      entries={[
        { term: t("qb.durable"), text: t("qb.i.durable") },
        { term: t("qb.exclusive"), text: t("qb.i.exclusive") },
        { term: t("qb.autoDelete"), text: t("qb.i.autoDelete") },
        { term: t("qb.ttl"), text: t("qb.i.ttl") },
        { term: t("qb.maxLength"), text: t("qb.i.maxLength") },
        { term: t("qb.overflow"), text: t("qb.i.overflow") },
        { term: t("qb.maxPriority"), text: t("qb.i.maxPriority") },
        { term: t("qb.deliveryLimit"), text: t("qb.i.deliveryLimit") },
        { term: t("qb.dlx"), text: t("qb.i.dlx") },
        { term: t("qb.dlrk"), text: t("qb.i.dlrk") },
      ]}
    />
  );
  return (
    <Card
      title={t("qb.title")}
      subtitle={t("qb.hint")}
      info={info}
      collapsible
      storageKey={`queue.${queueSlug}.config`}
      actions={
        !props.isDeadLetter && !a["x-dead-letter-exchange"] ? (
          <Button icon="plus" onClick={props.onCreateDlq}>
            {t("qb.createDlq")}
          </Button>
        ) : undefined
      }
    >
      <div className="grid gap-2">
        <ChipsSelect label={t("qb.type")} options={["classic", "quorum"]} value={props.queueType} disabled onSelect={() => undefined} />
        <div className="grid gap-x-4 sm:grid-cols-3">
          <SwitchField label={t("qb.durable")} checked={props.durable} disabled={quorum} onChange={(v) => props.onChange({ durable: v })} />
          <SwitchField label={t("qb.exclusive")} checked={props.exclusive} disabled={quorum} onChange={(v) => props.onChange({ exclusive: v })} />
          <SwitchField label={t("qb.autoDelete")} checked={props.autoDelete} disabled={quorum} onChange={(v) => props.onChange({ auto_delete: v })} />
        </div>
        <div className="grid gap-2 sm:grid-cols-2">
          <TextField label={t("qb.ttl")} value={val("x-message-ttl")} number onCommit={setArg("x-message-ttl")} />
          <TextField label={t("qb.maxLength")} value={val("x-max-length")} number onCommit={setArg("x-max-length")} />
          {quorum ? (
            <TextField label={t("qb.deliveryLimit")} value={val("x-delivery-limit")} number onCommit={setArg("x-delivery-limit")} />
          ) : (
            <TextField label={t("qb.maxPriority")} value={val("x-max-priority")} number onCommit={setArg("x-max-priority")} />
          )}
          <TextField label={t("qb.dlx")} value={val("x-dead-letter-exchange")} onCommit={setArg("x-dead-letter-exchange")} />
          <TextField label={t("qb.dlrk")} value={val("x-dead-letter-routing-key")} onCommit={setArg("x-dead-letter-routing-key")} />
        </div>
        <ChipsSelect
          label={t("qb.overflow")}
          options={["drop-head", "reject-publish", "reject-publish-dlx"]}
          value={val("x-overflow") || "drop-head"}
          onSelect={setArg("x-overflow")}
        />
        {!a["x-dead-letter-exchange"] && !props.isDeadLetter && (
          <p className="text-xs text-muted">{t("qb.createDlqHint")}</p>
        )}
      </div>
    </Card>
  );
}

export function BindingsCard(props: {
  bindings: Binding[];
  onAdd: (b: { exchange: string; type: string; routing_key: string; arguments: Record<string, unknown> }) => void;
  onDelete: (id: string) => void;
  readonly?: boolean;
}) {
  const [exchange, setExchange] = useState("");
  const [type, setType] = useState("direct");
  const [key, setKey] = useState("");
  const [args, setArgs] = useState("");
  const [bad, setBad] = useState(false);
  const info = (
    <InfoTooltip
      ariaLabel={t("bd.info")}
      entries={[
        { term: t("bd.exchange"), text: t("bd.i.exchange") },
        { term: t("bd.type"), text: t("bd.i.type") },
        { term: t("bd.key"), text: t("bd.i.key") },
        { term: t("bd.args"), text: t("bd.i.args") },
      ]}
    />
  );
  return (
    <Card title={t("bd.title")} subtitle={t("bd.hint")} info={info} collapsible storageKey={`queue.${useParams().queueSlug}.bindings`}>
      {props.bindings.length === 0 ? (
        <EmptyState label={t("common.empty")} icon="queues" />
      ) : (
        <RowList>
          {props.bindings.map((b) => (
            <Row
              key={b.id}
              title={
                <span>
                  {b.exchange} → <code>{b.routing_key || "*"}</code>
                </span>
              }
              subtitle={Object.keys(b.arguments).length ? JSON.stringify(b.arguments) : undefined}
              actions={
                props.readonly ? undefined : (
                  <IconButton label={t("common.delete")} icon="trash" variant="danger" onClick={() => props.onDelete(b.id)} />
                )
              }
            />
          ))}
        </RowList>
      )}
      {!props.readonly && (
        <form
          className="mt-3 grid gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            const parsed = parseJson<Record<string, unknown>>(args, {});
            setBad(parsed === null);
            if (parsed === null || !exchange) return;
            props.onAdd({ exchange, type, routing_key: key, arguments: parsed });
            setKey("");
          }}
        >
          <div className="grid gap-2 sm:grid-cols-2">
            <Field label={t("bd.exchange")} value={exchange} onChange={setExchange} />
            <Field label={t("bd.key")} value={key} onChange={setKey} />
          </div>
          <ChipsSelect label={t("bd.type")} options={["direct", "topic", "fanout", "headers"]} value={type} onSelect={setType} />
          {type === "headers" && (
            <Field label={t("bd.args")} value={args} onChange={setArgs} placeholder='{"x-match": "all", "x-source": "demo"}' />
          )}
          {bad && <p className="text-xs text-danger">{t("ch.badJson")}</p>}
          <div className="flex justify-end">
            <Button type="submit" icon="plus">
              {t("bd.add")}
            </Button>
          </div>
        </form>
      )}
    </Card>
  );
}

export function QueueStatsCard(props: { stats: QueueStats | null }) {
  const s = props.stats;
  return (
    <Card title={t("qs.title")} collapsible storageKey={`queue.${useParams().queueSlug}.stats`} noPadding>
      {s && (
        <div className="flex flex-wrap gap-2 px-4 py-3">
          <Badge tone="green">{`${t("qs.ready")}: ${s.ready}`}</Badge>
          <Badge tone="amber">{`${t("qs.unacked")}: ${s.unacked}`}</Badge>
          {s.held > 0 && <Badge tone="violet">{`${t("qs.held")}: ${s.held}`}</Badge>}
          {s.dead > 0 && <Badge tone="rose">{`${t("qs.dead")}: ${s.dead}`}</Badge>}
        </div>
      )}
      {s && s.consumers.length > 0 && (
        <RowList>
          {s.consumers.map((c) => (
            <Row
              key={c.tag}
              title={`${c.tag}${c.client ? ` (${c.client})` : ""}`}
              subtitle={`prefetch ${c.prefetch || "∞"} · ${t("qs.delivered")} ${c.delivered} · ${t("qs.unacked")} ${c.unacked} · ${c.last_seen}`}
            />
          ))}
        </RowList>
      )}
    </Card>
  );
}
