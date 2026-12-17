/** Wysłanie komunikatu na kolejkę z nagłówkami i właściwościami AMQP (priority, correlation-id, reply-to, TTL). */

import { useState } from "react";
import { useParams } from "react-router-dom";
import { t } from "../../shared/i18n";
import { Area, Button, Card, Field } from "../design_system";
import { parseJson } from "../channels";

export function SendCard(props: {
  onSend: (body: Record<string, unknown>) => Promise<boolean>;
  onBadJson: () => void;
}) {
  const [payload, setPayload] = useState("");
  const [headers, setHeaders] = useState("");
  const [amqp, setAmqp] = useState({ priority: "", correlation_id: "", reply_to: "", expiration: "" });
  const setProp = (key: keyof typeof amqp) => (v: string) => setAmqp({ ...amqp, [key]: v });
  const send = async () => {
    const parsed = parseJson<Record<string, unknown>>(payload, {});
    const hdrs = parseJson<Record<string, unknown>>(headers, {});
    if (parsed === null || hdrs === null) {
      props.onBadJson();
      return;
    }
    const properties = Object.fromEntries(Object.entries(amqp).filter(([, v]) => v !== ""));
    const ok = await props.onSend({
      payload: parsed,
      ...(headers ? { headers: hdrs } : {}),
      ...(Object.keys(properties).length ? { properties } : {}),
    });
    if (ok) setPayload("");
  };
  return (
    <Card title={t("q.sendTitle")} collapsible storageKey={`queue.${useParams().queueSlug}.send`}>
      <form
        className="grid gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void send();
        }}
      >
        <Area label={t("q.message")} value={payload} onChange={setPayload} rows={6} />
        <div className="grid gap-2 sm:grid-cols-2">
          <Field label={t("q.headers")} value={headers} onChange={setHeaders} placeholder='{"x-source": "demo"}' />
          <Field label={t("q.priority")} value={amqp.priority} number onChange={setProp("priority")} />
          <Field label={t("q.correlation")} value={amqp.correlation_id} onChange={setProp("correlation_id")} />
          <Field label={t("q.replyTo")} value={amqp.reply_to} onChange={setProp("reply_to")} />
          <Field label={t("q.expiration")} value={amqp.expiration} number onChange={setProp("expiration")} />
        </div>
        <div className="flex justify-end">
          <Button variant="primary" icon="send" type="submit">
            {t("q.send")}
          </Button>
        </div>
      </form>
    </Card>
  );
}
