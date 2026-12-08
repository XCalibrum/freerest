/** Kanały utworzone przez klientów (auto-deklaracja, AMQP `queue.declare`) nie mają systemu.
 * Karta pokazuje je na ekranie systemu, żeby dało się je przypiąć — wtedy trafiają do kontraktu systemu. */

import { useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import { Badge, Button, Card, Row, RowList } from "../design_system";

registerMessages({
  "cc.title": "Kanały utworzone przez klientów",
  "cc.hint": "Tematy i kolejki zadeklarowane przez zewnętrznych klientów, jeszcze bez systemu. Przypnij te, które należą do tego systemu.",
  "cc.attach": "Przypnij do systemu",
});

type Orphan = { id: string; slug: string; kind: "kafka" | "rabbit" };
type Channel = { id: string; slug: string; system: string; dead_letter_of?: string };

export function ClientChannelsCard(props: { sysSlug: string; onAttached: () => void }) {
  const [orphans, setOrphans] = useState<Orphan[]>([]);
  const [error, setError] = useState("");
  const load = () => {
    void Promise.all([api<Channel[]>("/api/topics"), api<Channel[]>("/api/queues")])
      .then(([topics, queues]) => {
        const free = (list: Channel[]) => (Array.isArray(list) ? list : []).filter((c) => !c.system && !c.dead_letter_of);
        setOrphans([
          ...free(topics).map((c) => ({ id: c.id, slug: c.slug, kind: "kafka" as const })),
          ...free(queues).map((c) => ({ id: c.id, slug: c.slug, kind: "rabbit" as const })),
        ]);
      })
      .catch(() => setOrphans([]));
  };
  useEffect(load, [props.sysSlug]);
  if (orphans.length === 0) return null;
  const attach = async (o: Orphan) => {
    try {
      await api(o.kind === "kafka" ? `/api/topics/${o.slug}` : `/api/queues/${o.id}`, {
        method: "PUT",
        json: { system: props.sysSlug },
      });
      setError("");
      load();
      props.onAttached();
    } catch (e) {
      setError(apiMessage(e));
    }
  };
  return (
    <Card title={t("cc.title")} subtitle={t("cc.hint")} count={orphans.length} collapsible storageKey={`system.${props.sysSlug}.clientChannels`} noPadding>
      {error && <p className="px-4 py-2 text-sm text-danger">{error}</p>}
      <RowList>
        {orphans.map((o) => (
          <Row
            key={`${o.kind}-${o.id}`}
            title={o.slug}
            actions={
              <span className="flex items-center gap-2">
                <Badge tone={o.kind === "kafka" ? "green" : "amber"}>{o.kind === "kafka" ? "Temat" : "Kolejka"}</Badge>
                <Button onClick={() => void attach(o)}>{t("cc.attach")}</Button>
              </span>
            }
          />
        ))}
      </RowList>
    </Card>
  );
}
