/** Konfiguracja tematu (W7) i grupy konsumentów z lagiem. */

import { useParams } from "react-router-dom";
import { registerMessages, t } from "../../shared/i18n";
import {
  Button,
  Card,
  ChipsSelect,
  EmptyState,
  InfoTooltip,
  Row,
  RowList,
  SwitchField,
  TextField,
} from "../design_system";
import { JsonField } from "../channels";

registerMessages({
  "tc.title": "Konfiguracja tematu",
  "tc.hint": "Parametry kanału — tak samo widzą je klienci podłączeni do freerest.",
  "tc.info": "Wyjaśnienie parametrów",
  "tc.i.partitions":
    "Ile kawałków dzieli temat. Z jednej partycji czyta naraz jeden konsument, więc więcej partycji to więcej równoległych czytających. Liczbę można tylko zwiększać, nie zmniejszać.",
  "tc.i.rf": "Ile kopii partycji leży na różnych serwerach. Więcej kopii to większa odporność na awarię serwera.",
  "tc.i.retentionMs": "Jak długo wiadomości leżą na temacie, w milisekundach. Wartość -1 to bez limitu czasu.",
  "tc.i.retentionBytes": "Ile bajtów wiadomości mieści jedna partycja. Wartość -1 to bez limitu rozmiaru.",
  "tc.i.maxBytes": "Maksymalny rozmiar jednej wiadomości w bajtach. Większa wiadomość nie wejdzie na temat.",
  "tc.i.cleanup": "delete: wiadomości znikają po czasie albo rozmiarze. compact: zostaje tylko ostatnia wersja wiadomości z danym kluczem.",
  "tc.i.schema": "Wzór, którego ma się trzymać JSON wiadomości. Wiadomość niezgodna ze wzorem zostaje odrzucona.",
  "tc.i.deadLetter": "Tam trafiają wiadomości odrzucone przez konsumentów. Do DLT widać w tej samej karcie.",
  "tc.i.retries": "Ile razy konsument próbuje przetworzyć wiadomość, zanim trafi do DLT.",
  "tc.i.retryDelay": "Ile czasu mija między próbami, w milisekundach.",
  "tc.partitions": "Partycje (tylko w górę)",
  "tc.rf": "Replication factor",
  "tc.retentionMs": "retention.ms (-1 = bez limitu)",
  "tc.retentionBytes": "retention.bytes (-1 = bez limitu)",
  "tc.cleanup": "cleanup.policy",
  "tc.maxBytes": "max.message.bytes",
  "tc.schema": "JSON Schema payloadu (opcjonalnie)",
  "tc.deadLetter": "Dead letter topic ({temat}.DLT)",
  "tc.deadLetterHint": "Rekordy odrzucone przez konsumenta trafiają do DLT z nagłówkami przyczyny.",
  "tc.retries": "Tematy retry przed DLT",
  "tc.retryDelay": "Opóźnienie retry [ms]",
  "cg.title": "Grupy konsumentów",
  "cg.hint": "Kto czyta temat: offset zatwierdzony, koniec logu i lag per partycja.",
  "cg.earliest": "Od początku",
  "cg.latest": "Na koniec",
  "cg.lag": "lag",
  "cg.active": "aktywna",
  "cg.noCommit": "brak zatwierdzonego offsetu",
});

export type TopicConfig = {
  partitions: number;
  replication_factor: number;
  retention_ms: number;
  retention_bytes: number;
  cleanup_policy: string;
  max_message_bytes: number;
  schema: Record<string, unknown> | null;
  dead_letter: boolean;
  retries: number;
  retry_delay_ms: number;
  state: string;
  reject: { percent: number; when: { field: string; op: string; value?: unknown } | null };
};

export type ConsumerGroup = {
  group: string;
  clients: string[];
  state?: string;
  members?: number;
  last_seen: string | null;
  lag: number;
  partitions: { partition: number; committed: number | null; end: number; lag: number | null }[];
};

export function TopicConfigCard(props: {
  config: TopicConfig;
  onChange: (patch: Partial<TopicConfig>) => void;
  isDeadLetter: boolean;
}) {
  const { topicSlug } = useParams();
  const c = props.config;
  const num = (key: keyof TopicConfig) => (v: string) => props.onChange({ [key]: Number(v) });
  const info = (
    <InfoTooltip
      ariaLabel={t("tc.info")}
      entries={[
        { term: t("tc.partitions"), text: t("tc.i.partitions") },
        { term: t("tc.rf"), text: t("tc.i.rf") },
        { term: t("tc.retentionMs"), text: t("tc.i.retentionMs") },
        { term: t("tc.retentionBytes"), text: t("tc.i.retentionBytes") },
        { term: t("tc.maxBytes"), text: t("tc.i.maxBytes") },
        { term: t("tc.cleanup"), text: t("tc.i.cleanup") },
        { term: t("tc.schema"), text: t("tc.i.schema") },
        { term: t("tc.deadLetter"), text: t("tc.i.deadLetter") },
        { term: t("tc.retries"), text: t("tc.i.retries") },
        { term: t("tc.retryDelay"), text: t("tc.i.retryDelay") },
      ]}
    />
  );
  return (
    <Card title={t("tc.title")} subtitle={t("tc.hint")} info={info} collapsible storageKey={`topic.${topicSlug}.config`}>
      <div className="grid gap-2">
        <div className="grid gap-2 sm:grid-cols-2">
          <TextField label={t("tc.partitions")} value={String(c.partitions)} number onCommit={num("partitions")} />
          <TextField label={t("tc.rf")} value={String(c.replication_factor)} number onCommit={num("replication_factor")} />
          <TextField label={t("tc.retentionMs")} value={String(c.retention_ms)} number onCommit={num("retention_ms")} />
          <TextField label={t("tc.retentionBytes")} value={String(c.retention_bytes)} number onCommit={num("retention_bytes")} />
          <TextField label={t("tc.maxBytes")} value={String(c.max_message_bytes)} number onCommit={num("max_message_bytes")} />
        </div>
        <ChipsSelect
          label={t("tc.cleanup")}
          options={["delete", "compact", "compact,delete"]}
          value={c.cleanup_policy}
          onSelect={(v) => props.onChange({ cleanup_policy: v })}
        />
        {!props.isDeadLetter && (
          <>
            <SwitchField
              label={t("tc.deadLetter")}
              hint={t("tc.deadLetterHint")}
              checked={c.dead_letter}
              onChange={(v) => props.onChange({ dead_letter: v })}
            />
            <div className="grid gap-2 sm:grid-cols-2">
              <TextField label={t("tc.retries")} value={String(c.retries)} number onCommit={num("retries")} />
              <TextField label={t("tc.retryDelay")} value={String(c.retry_delay_ms)} number onCommit={num("retry_delay_ms")} />
            </div>
            <JsonField
              label={t("tc.schema")}
              value={c.schema}
              onCommit={(v) => props.onChange({ schema: v as TopicConfig["schema"] })}
            />
          </>
        )}
      </div>
    </Card>
  );
}

export function ConsumerGroupsCard(props: {
  groups: ConsumerGroup[];
  onReset: (group: string, to: "earliest" | "latest") => void;
}) {
  const { topicSlug } = useParams();
  return (
    <Card title={t("cg.title")} subtitle={t("cg.hint")} collapsible storageKey={`topic.${topicSlug}.groups`} noPadding>
      {props.groups.length === 0 ? (
        <EmptyState label={t("common.empty")} icon="events" />
      ) : (
        <RowList>
          {props.groups.map((g) => (
            <Row
              key={g.group}
              title={
                <span>
                  {g.group} · {t("cg.lag")} <strong>{g.lag}</strong>
                  {g.state ? ` · ${t("cg.active")} (${g.state})` : ""}
                </span>
              }
              subtitle={[
                g.clients.join(", ") || "—",
                g.partitions.map((p) => `p${p.partition}: ${p.committed ?? "—"}/${p.end}`).join("  "),
                g.partitions.some((p) => p.committed === null) ? t("cg.noCommit") : "",
                g.last_seen ?? "",
              ]
                .filter(Boolean)
                .join(" · ")}
              actions={
                <>
                  <Button onClick={() => props.onReset(g.group, "earliest")}>{t("cg.earliest")}</Button>
                  <Button onClick={() => props.onReset(g.group, "latest")}>{t("cg.latest")}</Button>
                </>
              }
            />
          ))}
        </RowList>
      )}
    </Card>
  );
}
