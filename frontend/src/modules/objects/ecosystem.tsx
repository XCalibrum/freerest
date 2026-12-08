/** Udostępnione interfejsy obiektu w systemie: pełne adresy REST, SOAP, tematu i kolejki do skopiowania.
 * Pola obiektu są w osobnej sekcji ekranu, więc tu ich nie powtarzamy. */

import { Link } from "react-router-dom";
import { t } from "../../shared/i18n";
import { Badge, Card, CopyText, type TintColor } from "../design_system";
import { CHANNEL_TONE } from "../folders";

export type ObjectExposure = {
  system: string;
  rest: {
    service_id: string;
    service_slug: string;
    base_url: string;
    readonly: boolean;
    endpoints: { id: string; method: string; path: string; url: string }[];
  } | null;
  soap: {
    service_id: string;
    service_slug: string;
    url: string;
    readonly: boolean;
    operations: { id: string; name: string }[];
  } | null;
  topic: {
    id: string;
    slug: string;
    name: string;
    readonly: boolean;
  } | null;
  queue: {
    id: string;
    slug: string;
    name: string;
    exchange: string;
    routing_key: string;
    durable: boolean;
    readonly: boolean;
  } | null;
};

const METHOD_TONE: Record<string, TintColor> = {
  GET: "green",
  POST: "blue",
  PUT: "amber",
  PATCH: "violet",
  DELETE: "rose",
};

/** Jeden interfejs: nagłówek z linkiem do usługi/kanału i wiersze adresów. */
function Block(props: { title: string; tone: TintColor; to: string; children: React.ReactNode }) {
  return (
    <div className="border-b border-line last:border-b-0">
      <div className="flex flex-wrap items-center gap-2 bg-raised/40 px-4 py-2">
        <Link to={props.to} className="text-sm font-medium hover:underline">
          {props.title}
        </Link>
      </div>
      <ul className="divide-y divide-line text-sm">{props.children}</ul>
    </div>
  );
}

function Line(props: { label: React.ReactNode; text: string; copyLabel: string }) {
  return (
    <li className="grid items-center gap-x-3 gap-y-1 px-4 py-2 sm:grid-cols-[5.5rem_minmax(0,1fr)]">
      <span className="text-xs text-muted">{props.label}</span>
      <CopyText text={props.text} label={props.copyLabel} />
    </li>
  );
}

export function ObjectInterfaces(props: {
  systemSlug: string;
  apiBase: string;
  objectKey: string;
  /** pole-identyfikator obiektu: tym zastępuje się {id} w adresach */
  idField?: string;
  /** pola „wyszukiwane w adresie”: wartości wchodzą w złożony adres /{obiekt}/{kod}/{nazwa} */
  searchKeys?: string[];
  exposure: ObjectExposure;
}) {
  const { exposure, apiBase } = props;
  const sys = exposure.system || props.systemSlug;
  const full = (url: string) => (/^https?:/.test(url) ? url : `${apiBase}${url}`);
  // kolejność zgodna z backendem: identyfikator (jeśli jest), potem pola-search w kolejności pól
  const searchKeys = [props.idField, ...(props.searchKeys ?? [])].filter(Boolean) as string[];
  const searchUrl =
    exposure.rest && searchKeys.length > 0
      ? `${full(exposure.rest.base_url)}/${props.objectKey}/${searchKeys.map((k) => `{${k}}`).join("/")}`
      : "";
  return (
    <Card
      title={t("objects.interfaces")}
      collapsible
      storageKey={`object.${props.objectKey}.interfaces`}
      noPadding
    >
      {exposure.rest && (
        <Block title={t("objects.restTitle")} tone={CHANNEL_TONE.rest} to={`/systemy/${sys}/uslugi/${exposure.rest.service_slug}`}>
          <li className="px-4 py-1.5 text-xs text-muted">
            {t("objects.idIs")} <code>{props.idField || t("objects.idInternal")}</code>
          </li>
          {exposure.rest.endpoints.map((ep) => (
            <Line
              key={ep.id}
              label={<Badge tone={METHOD_TONE[ep.method] ?? "blue"}>{ep.method}</Badge>}
              text={full(ep.url)}
              copyLabel={`${ep.method} ${ep.path}`}
            />
          ))}
          {searchUrl && (
            <Line
              label={t("objects.searchUrl")}
              text={searchUrl}
              copyLabel={`${t("objects.searchUrl")} ${props.objectKey}`}
            />
          )}
        </Block>
      )}
      {exposure.soap && (
        <Block title={t("objects.soapTitle")} tone={CHANNEL_TONE.soap} to={`/systemy/${sys}/uslugi/${exposure.soap.service_slug}`}>
          <Line label="POST" text={full(exposure.soap.url)} copyLabel={exposure.soap.service_slug} />
          {exposure.soap.operations.map((op) => (
            <Line key={op.id} label={<Badge tone={CHANNEL_TONE.soap}>op</Badge>} text={op.name} copyLabel={op.name} />
          ))}
        </Block>
      )}
      {exposure.topic && (
        <Block title={t("objects.topicTitle")} tone={CHANNEL_TONE.kafka} to={`/systemy/${sys}/eventy/${exposure.topic.slug}`}>
          <Line label={t("objects.topic")} text={exposure.topic.slug} copyLabel={exposure.topic.slug} />
          <Line
            label={t("objects.publish")}
            text={`POST ${apiBase}/api/topics/${exposure.topic.slug}/publish`}
            copyLabel={`${t("objects.publish")} ${exposure.topic.slug}`}
          />
          <Line
            label={t("objects.consume")}
            text={`GET ${apiBase}/api/topics/${exposure.topic.slug}/consume?group=moja-grupa`}
            copyLabel={`${t("objects.consume")} ${exposure.topic.slug}`}
          />
          <Line
            label={t("objects.events")}
            text={`${props.objectKey}.created · ${props.objectKey}.updated · ${props.objectKey}.deleted`}
            copyLabel={t("objects.events")}
          />
        </Block>
      )}
      {exposure.queue && (
        <Block title={t("objects.queueTitle")} tone={CHANNEL_TONE.rabbit} to={`/systemy/${sys}/kolejki/${exposure.queue.slug}`}>
          <Line label={t("objects.exchange")} text={exposure.queue.exchange} copyLabel={t("objects.exchange")} />
          <Line label={t("objects.queue")} text={exposure.queue.slug} copyLabel={t("objects.queue")} />
          <Line label={t("objects.routingKey")} text={exposure.queue.routing_key} copyLabel={t("objects.routingKey")} />
          <Line
            label={t("objects.publish")}
            text={`POST ${apiBase}/api/queues/${exposure.queue.slug}/messages`}
            copyLabel={`${t("objects.publish")} ${exposure.queue.slug}`}
          />
        </Block>
      )}
    </Card>
  );
}
