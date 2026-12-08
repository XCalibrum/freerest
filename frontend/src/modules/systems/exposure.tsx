/** Kontrakt systemu: co freerest wystawia zamiast prawdziwego systemu — REST, SOAP, tematy i kolejki.
 * Jeden adres = jeden wiersz: metoda, pełny URL do skopiowania, klucz dostępu, co publikuje, stan. */

import { type ReactNode } from "react";
import { Link } from "react-router-dom";
import { registerMessages, t } from "../../shared/i18n";
import { Badge, Card, CopyText, IconButton, InfoTooltip, Pencil, PencilLink, type TintColor } from "../design_system";

export { CopyText };
import type { Access, ChannelDef } from ".";

registerMessages({
  "ex.copy": "Kopiuj",
  "ex.copied": "Skopiowano",
  "ex.rest": "REST",
  "ex.soap": "SOAP",
  "ex.kafka": "Tematy",
  "ex.rabbit": "Kolejki",
  "ex.restHint": "Wołaj te adresy zamiast prawdziwego API. Kliknij wiersz, żeby zmienić odpowiedź.",
  "ex.soapHint": "Jeden adres na usługę. Operację wybiera element w <soap:Body>.",
  "ex.kafkaHint": "Tematy, na które system publikuje zdarzenia. Czytaj je swoim konsumentem albo przez HTTP.",
  "ex.rabbitHint": "Kolejki z komunikatami systemu. Konsumuj i publikuj klientem AMQP albo przez HTTP.",
  "ex.bootstrap": "bootstrap.servers",
  "ex.kafkaWire": "freerest ma wbudowany serwer — ten adres dostaje producent i konsument",
  "ex.amqpUrl": "URL AMQP",
  "ex.amqpWire": "freerest ma wbudowany serwer — ten adres dostaje klient AMQP, vhost /",
  "ex.brokerDown": "serwer freerest nie działa:",
  "ex.brokerOff": "serwer wyłączony w konfiguracji — dostęp tylko przez adresy HTTP przy kanale",
  "ex.brokerInfo": "Jak podłączyć klienta do serwera",
  "ex.publish": "publikuj",
  "ex.consume": "czytaj",
  "ex.fromObject": "z obiektu",
  "ex.custom": "własna",
  "ex.auth": "nagłówek",
  "ex.noAuth": "bez klucza",
  "ex.emits": "→",
  "ex.empty": "Brak. Dodaj usługę plusem albo przypnij obiekt.",
  "ex.emptyChannels": "Brak. Dodaj plusem albo przypnij obiekt.",
  "ex.key": "klucz",
  "ex.partitions": "partycje",
  "ex.fault.unavailable": "niedostępna",
  "ex.fault.timeout": "timeout",
  "ex.fault.reset": "zrywa połączenie",
  "ex.fault.slow": "opóźniona",
  "ex.fault.error": "błąd",
  "ex.fault.bad_request": "błędny request",
  "ex.state.paused": "wstrzymany",
  "ex.state.unavailable": "niedostępny",
});

const METHOD_TONE: Record<string, TintColor> = {
  GET: "green",
  POST: "blue",
  PUT: "amber",
  PATCH: "violet",
  DELETE: "rose",
};

function FaultBadge(props: { mode?: string }) {
  if (!props.mode || props.mode === "ok") return null;
  return <Badge tone="rose">{t(`ex.fault.${props.mode}`)}</Badge>;
}

function Origin(props: { object?: string; sysSlug: string }) {
  return props.object ? (
    <Link
      to={`/systemy/${props.sysSlug}/obiekty/${props.object}`}
      className="text-xs text-muted underline-offset-2 hover:underline"
    >
      {t("ex.fromObject")} {props.object}
    </Link>
  ) : (
    <span className="text-xs text-muted">{t("ex.custom")}</span>
  );
}

/** Sekcja protokołu: zwijana karta z liczbą punktów wejścia i opisem. */
function Section(props: {
  id: string;
  sysSlug: string;
  title: string;
  count: number;
  hint: string;
  tone: TintColor;
  /** „+” w nagłówku sekcji: dodaje usługę albo kanał tego rodzaju */
  add?: { label: string; onClick: () => void };
  children: ReactNode;
}) {
  return (
    <Card
      actions={
        props.add ? (
          <IconButton label={props.add.label} icon="plus" variant="accent" onClick={props.add.onClick} />
        ) : undefined
      }
      id={props.id}
      title={props.title}
      count={props.count}
      tone={props.tone}
      subtitle={props.hint}
      collapsible
      storageKey={`system.${props.sysSlug}.${props.id}`}
      noPadding
    >
      {props.children}
    </Card>
  );
}

export type AddKind = "rest" | "soap" | "kafka" | "rabbit";
const ADD_LABEL: Record<AddKind, string> = {
  rest: "sys.addRest",
  soap: "sys.addSoap",
  kafka: "sys.addTopic",
  rabbit: "sys.addQueue",
};
const addProp = (kind: AddKind, onAdd?: (kind: AddKind) => void) =>
  onAdd ? { label: t(ADD_LABEL[kind]), onClick: () => onAdd(kind) } : undefined;

export function RestSoapSections(props: {
  access: Access;
  sysSlug: string;
  apiBase: string;
  onAdd?: (kind: AddKind) => void;
}) {
  const { access, sysSlug, apiBase } = props;
  const of = (type: string) => access.services.filter((s) => s.type === type);
  return (
    <>
      {(["rest", "soap"] as const).map((type) => (
        <Section
          key={type}
          id={type}
          sysSlug={sysSlug}
          title={type === "rest" ? t("ex.rest") : t("ex.soap")}
          count={of(type).flatMap((s) => s.endpoints).length}
          hint={t(type === "rest" ? "ex.restHint" : "ex.soapHint")}
          tone={type === "rest" ? "blue" : "violet"}
          add={addProp(type, props.onAdd)}
        >
          {of(type).length === 0 && <p className="px-4 py-3 text-sm text-muted">{t("ex.empty")}</p>}
          {of(type).map((svc) => (
            <div key={svc.slug} className="border-b border-line last:border-b-0">
              <div className="flex flex-wrap items-center gap-2 border-b border-line bg-raised/40 px-4 py-2.5">
                <PencilLink to={`/systemy/${sysSlug}/uslugi/${svc.slug}`}>{svc.slug}</PencilLink>
                <Origin object={svc.managed_object} sysSlug={sysSlug} />
                <FaultBadge mode={svc.fault_mode} />
                <span className="ml-auto min-w-0">
                  <CopyText text={`${type === "soap" ? "POST " : ""}${apiBase}${svc.base_url}`} label={svc.slug} />
                </span>
              </div>
              <ul className="divide-y divide-line text-sm">
                {svc.endpoints.map((e) => {
                  const emits = [e.publish_topic, e.publish_queue, e.publish_webhook && `webhook ${e.publish_webhook.toUpperCase()}`].filter(Boolean);
                  return (
                    <li key={e.id}>
                      <Link
                        to={`/systemy/${sysSlug}/uslugi/${svc.slug}/endpointy/${e.id}`}
                        className="grid items-center gap-x-3 gap-y-1 px-4 py-2 transition-colors hover:bg-raised sm:grid-cols-[4.5rem_minmax(0,1fr)_auto]"
                      >
                        <span>
                          <Badge tone={type === "soap" ? "violet" : (METHOD_TONE[e.method] ?? "blue")}>
                            {type === "soap" ? "op" : e.method}
                          </Badge>
                        </span>
                        <code className="min-w-0 break-all text-xs">{e.path}</code>
                        <span className="flex flex-wrap items-center gap-1 text-xs text-muted">
                          {e.auth_header ? `${t("ex.auth")} ${e.auth_header}` : t("ex.noAuth")}
                          {emits.length > 0 && (
                            <span>
                              {t("ex.emits")} {emits.join(" + ")}
                            </span>
                          )}
                          <FaultBadge mode={e.fault_mode} />
                          <Pencil />
                        </span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </Section>
      ))}
    </>
  );
}

function ChannelRow(props: {
  ch: ChannelDef;
  sysSlug: string;
  details: ReactNode;
  http: [string, string][];
  deadLetter?: ChannelDef;
}) {
  const { ch, sysSlug } = props;
  const route = ch.channel === "kafka" ? "eventy" : "kolejki";
  const state = ch.config?.state;
  return (
    <li className="grid gap-1.5 px-4 py-2.5">
      <div className="flex flex-wrap items-center gap-2">
        <PencilLink to={`/systemy/${sysSlug}/${route}/${ch.slug}`} className="text-sm font-medium">
          {ch.slug}
        </PencilLink>
        <span className="flex flex-wrap items-center gap-1.5 text-xs text-muted">{props.details}</span>
        {props.deadLetter && (
          <Link to={`/systemy/${sysSlug}/${route}/${props.deadLetter.slug}`}>
            <Badge tone="rose">{props.deadLetter.slug}</Badge>
          </Link>
        )}
        {state && state !== "ok" && <Badge tone="rose">{t(`ex.state.${state}`)}</Badge>}
        <span className="ml-auto">
          <Origin object={ch.managed_object} sysSlug={sysSlug} />
        </span>
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {props.http.map(([label, url]) => (
          <span key={label} className="flex min-w-0 items-center gap-1 text-xs text-muted">
            {label}: <CopyText text={url} label={`${label} ${ch.slug}`} />
          </span>
        ))}
      </div>
    </li>
  );
}

export function ChannelSections(props: {
  access: Access;
  sysSlug: string;
  apiBase: string;
  onAdd?: (kind: AddKind) => void;
}) {
  const { access, sysSlug, apiBase } = props;
  const topics = access.topics.filter((x) => !x.dead_letter_of);
  const queues = access.queues.filter((x) => !x.dead_letter_of);
  const dltOf = (list: ChannelDef[], slug: string) =>
    list.find((x) => x.dead_letter_of === slug && /\.(DLT|dlq)$/.test(x.slug));
  // bez skonfigurowanego brokera kanały obsługuje sam freerest: adresy HTTP są przy każdym kanale
  const brokerLine = (label: string, url: string | undefined, error: string | undefined, hint: string) => (
    <div className="flex flex-wrap items-center gap-1 border-b border-line px-4 py-2 text-xs text-muted">
      {url ? (
        <>
          {label}: <CopyText text={url} />{" "}
          <InfoTooltip ariaLabel={t("ex.brokerInfo")} entries={[{ term: label, text: hint }]} />
        </>
      ) : error ? (
        <span className="text-danger">
          {t("ex.brokerDown")} {error}
        </span>
      ) : (
        <span>{t("ex.brokerOff")}</span>
      )}
    </div>
  );
  return (
    <>
      <Section id="kafka" sysSlug={sysSlug} title={t("ex.kafka")} count={topics.length} hint={t("ex.kafkaHint")} tone="green" add={addProp("kafka", props.onAdd)}>
        {brokerLine(t("ex.bootstrap"), access.brokers?.kafka, access.brokers?.kafka_error, t("ex.kafkaWire"))}
          {topics.length === 0 ? (
            <p className="px-4 py-3 text-sm text-muted">{t("ex.emptyChannels")}</p>
          ) : (
            <ul className="divide-y divide-line text-sm">
              {topics.map((ch) => (
                <ChannelRow
                  key={ch.id}
                  ch={ch}
                  sysSlug={sysSlug}
                  deadLetter={dltOf(access.topics, ch.slug)}
                  details={
                    <Badge tone="green">
                      {ch.config?.partitions ?? 1} {t("ex.partitions")}
                    </Badge>
                  }
                  http={[
                    [t("ex.publish"), `POST ${apiBase}/api/topics/${ch.slug}/publish`],
                    [t("ex.consume"), `GET ${apiBase}/api/topics/${ch.slug}/consume?group=moja-grupa`],
                  ]}
                />
              ))}
            </ul>
          )}
      </Section>
      <Section id="rabbit" sysSlug={sysSlug} title={t("ex.rabbit")} count={queues.length} hint={t("ex.rabbitHint")} tone="amber" add={addProp("rabbit", props.onAdd)}>
        {brokerLine(t("ex.amqpUrl"), access.brokers?.rabbitmq, access.brokers?.rabbitmq_error, t("ex.amqpWire"))}
          {queues.length === 0 ? (
            <p className="px-4 py-3 text-sm text-muted">{t("ex.emptyChannels")}</p>
          ) : (
            <ul className="divide-y divide-line text-sm">
              {queues.map((ch) => (
                <ChannelRow
                  key={ch.id}
                  ch={ch}
                  sysSlug={sysSlug}
                  deadLetter={dltOf(access.queues, ch.slug)}
                  details={
                    <>
                      <Badge tone="amber">{ch.queue_type ?? "classic"}</Badge>
                      <code className="font-mono">
                        {ch.exchange ? `${ch.exchange} → ${ch.routing_key}` : `${t("ex.key")}: ${ch.routing_key ?? ch.slug}`}
                      </code>
                    </>
                  }
                  http={[
                    [t("ex.publish"), `POST ${apiBase}/api/queues/${ch.slug}/messages`],
                    [t("ex.consume"), `POST ${apiBase}/api/queues/${ch.slug}/consume`],
                  ]}
                />
              ))}
            </ul>
          )}
      </Section>
    </>
  );
}
