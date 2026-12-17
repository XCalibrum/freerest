/** Tester: wyślij żądanie do mocka (REST = JSON, SOAP = koperta XML) i zobacz odpowiedź. */

import { useEffect, useState } from "react";
import { rawCall } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import { Area, Button, Card, ChipsSelect, Field } from "../design_system";
import type { Endpoint, Service } from ".";

registerMessages({
  "sys.body": "Ciało JSON",
  "sys.xmlBody": "Koperta SOAP (XML)",
  "sys.header": "Nagłówek",
  "sys.param": "Parametr",
  "sys.xmlHint":
    "SOAP: wysyłasz XML, a nie JSON. Pola z <Body> trafiają do bindingów {{request.body.pole}}.",
});

/** Koperta z operacją i polami ciała zdefiniowanymi w endpoincie. Użytkownik wypełnia wartości. */
export function envelopeTemplate(ep: Endpoint): string {
  const fields = ((ep.spec.params ?? []) as { name?: string; in?: string }[])
    .filter((p) => (p.in ?? "query") === "body")
    .map((p) => `      <ns:${p.name}>?</ns:${p.name}>`)
    .join("\n");
  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" xmlns:ns="urn:freerest">',
    "  <soap:Body>",
    `    <ns:${ep.path}>`,
    ...(fields ? [fields] : []),
    `    </ns:${ep.path}>`,
    "  </soap:Body>",
    "</soap:Envelope>",
  ].join("\n");
}

/** Ciało do pokazania: XML zostaje tekstem, JSON zostaje sformatowany. */
export function formatBody(body: unknown): string {
  return typeof body === "string" ? body : JSON.stringify(body, null, 2);
}

export function Tester(props: {
  className?: string;
  sysSlug: string;
  svcSlug: string;
  service: Service;
  endpoints: Endpoint[];
}) {
  const isSoap = props.service.type === "soap";
  const options = props.endpoints.map((e) =>
    isSoap ? e.path : `${e.method} ${e.path}`,
  );
  const [picked, setSelected] = useState("");
  // endpoint dochodzi już po starcie ekranu, więc bez tego tester nigdy nic by nie wybrał
  const selected = options.includes(picked) ? picked : (options[0] ?? "");
  const [values, setValues] = useState<Record<string, string>>({});
  const [bodyText, setBodyText] = useState("");
  const [badBody, setBadBody] = useState("");
  const [result, setResult] = useState<{ status: number; body: unknown; latencyMs: number } | null>(null);
  const ep = props.endpoints.find((e) => (isSoap ? e.path : `${e.method} ${e.path}`) === selected);
  const pathParams = ep && !isSoap ? [...ep.path.matchAll(/\{(\w+)\}/g)].map((m) => m[1]) : [];
  const authHeader = ((ep?.spec.auth ?? {}) as { header?: string }).header;
  // przy SOAP podpowiadamy gotową kopertę z operacją i polami ciała
  useEffect(() => {
    if (isSoap && ep) setBodyText(envelopeTemplate(ep));
  }, [isSoap, ep?.id]);
  const send = async () => {
    if (!ep) return;
    setBadBody("");
    let concrete = ep.path;
    for (const p of pathParams) concrete = concrete.replace(`{${p}}`, encodeURIComponent(values[p] ?? ""));
    const query = Object.entries(values)
      .filter(([k]) => k.startsWith("q."))
      .map(([k, v]) => `${k.slice(2)}=${encodeURIComponent(v)}`)
      .join("&");
    const path = isSoap
      ? `/soap/${props.sysSlug}/${props.svcSlug}`
      : `/mock/${props.sysSlug}/${props.svcSlug}${concrete}${query ? `?${query}` : ""}`;
    const headers: Record<string, string> = {};
    if (authHeader && values[authHeader]) headers[authHeader] = values[authHeader];
    if (isSoap) {
      setResult(await rawCall(path, { method: "POST", xml: bodyText, headers }));
      return;
    }
    if (bodyText) {
      try {
        const parsed = JSON.parse(bodyText) as unknown;
        setResult(await rawCall(path, { method: ep.method, json: parsed, headers }));
      } catch {
        setBadBody(t("sys.badJson"));
      }
      return;
    }
    setResult(await rawCall(path, { method: ep.method, headers }));
  };
  return (
    <Card title={t("sys.tester")} className={props.className} collapsible storageKey={`service.${props.svcSlug}.tester`}>
      <div className="grid gap-3">
        {options.length === 0 ? (
          <p className="text-sm text-muted">{t("common.empty")}</p>
        ) : (
          <ChipsSelect
            label={isSoap ? t("sys.operation") : t("sys.endpoints")}
            options={options}
            value={selected}
            onSelect={setSelected}
          />
        )}
        {ep && (
          <>
            {isSoap && <p className="text-xs text-muted">{t("sys.xmlHint")}</p>}
            <div className="grid gap-3 sm:grid-cols-2">
              {pathParams.map((p) => (
                <Field
                  key={p}
                  label={`${t("sys.param")} ${p}`}
                  value={values[p] ?? ""}
                  onChange={(v) => setValues({ ...values, [p]: v })}
                />
              ))}
              {authHeader && (
                <Field
                  label={`${t("sys.header")} ${authHeader}`}
                  value={values[authHeader] ?? ""}
                  onChange={(v) => setValues({ ...values, [authHeader]: v })}
                />
              )}
            </div>
            <Area
              label={isSoap ? t("sys.xmlBody") : t("sys.body")}
              value={bodyText}
              onChange={(v) => {
                setBadBody("");
                setBodyText(v);
              }}
              rows={isSoap ? 10 : 6}
            />
            {badBody && <p className="text-sm text-danger">{badBody}</p>}
            <div className="flex justify-end">
              <Button variant="primary" icon="send" onClick={() => void send()}>
                {t("sys.send")}
              </Button>
            </div>
          </>
        )}
        {result && (
          <div>
            <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">
              {t("sys.calls")}
            </h3>
            <pre className="overflow-x-auto rounded-lg bg-raised p-3 font-mono text-xs">
              {result.status} ({result.latencyMs} ms) {"\n"}
              {formatBody(result.body)}
            </pre>
          </div>
        )}
      </div>
    </Card>
  );
}
