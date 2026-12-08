/** Edytor endpointu jako podwidok: metoda, ścieżka, auth, delay, odpowiedź i katalog bindingów. */

import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, apiMessage } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import {
  Area,
  Badge,
  Button,
  Card,
  ChipsSelect,
  ConfirmDialog,
  ErrorNote,
  Field,
  IconButton,
  LinkButton,
  Page,
  type Crumb,
} from "../design_system";
import { AdvancedOnly } from "../shell";
import { useSystems } from ".";
import type { Endpoint } from ".";
import { BehaviorCard } from "./behavior-card";
import { FaultCard, type FaultPresets, type FaultValue } from "./fault-card";
import { NegativesCard, normalizeRules, type NegativeRule } from "./negatives-card";
import { fieldsToXml, soapPreview, xmlToFields } from "./soap-preview";

registerMessages({
  "sys.body": "Ciało JSON",
  "ep.xmlBody": "Treść odpowiedzi (XML)",
  "ep.xmlHint":
    "Wpisz elementy odpowiedzi operacji. Freerest sam owinie je w kopertę SOAP i element <operacjaResponse>. Bindingi jak w JSON, np. <id>{{record.id}}</id>.",
  "sys.badXml": "Niepoprawny XML.",
  "sys.xmlPreview": "Tak odpowie freerest (podgląd koperty)",
  "sys.status": "Status",
  "sys.authHeader": "Nagłówek uwierzytelnienia",
  "sys.authExpected": "Oczekiwana wartość (dosłownie)",
  "sys.catalog": "Katalog bindingów",
  "sys.response": "Odpowiedź",
  "sys.advanced": "Zachowanie, eventy i kolejki (JSON)",
  "sys.copied": "Skopiowano",
  "sys.badJson": "Niepoprawny JSON.",
});

type Obj = Record<string, unknown>;
type Spec = Record<string, unknown> & {
  auth?: { header?: string; expected?: string; fail_status?: number; fail_code?: string };
  delay?: string;
  success?: { status?: number; body?: unknown };
};

/** Podwidok wywoływany trasą /systemy/:sysSlug/uslugi/:svcSlug/endpointy/:epId. */
export function EndpointEditor() {
  const { sysSlug = "", svcSlug = "", epId = "" } = useParams();
  const navigate = useNavigate();
  const { systems } = useSystems();
  const [endpoint, setEndpoint] = useState<Endpoint | null>(null);
  const [isSoap, setIsSoap] = useState(false);
  const [error, setError] = useState("");
  const load = () =>
    void api<Endpoint>(`/api/endpoints/${epId}`)
      .then((found) => {
        setEndpoint(found);
        setError("");
      })
      .catch((e: unknown) => setError(apiMessage(e)));
  useEffect(load, [epId]);
  // przy SOAP „ścieżka” to nazwa operacji, a ciało zwraca się kopertą XML — ekran musi to mówić
  useEffect(() => {
    void api<{ slug: string; type: string }[]>(`/api/systems/${sysSlug}/services`)
      .then((list) => setIsSoap(list.find((s) => s.slug === svcSlug)?.type === "soap"))
      .catch(() => setIsSoap(false));
  }, [sysSlug, svcSlug]);
  // endpoint mógł zostać usunięty albo link jest stary: ekran mówi co widzi, a nie milczy
  if (!endpoint)
    return error ? (
      <Page
        title={t("sys.endpoint")}
        crumbs={[
          { label: t("nav.systems"), to: "/systemy" },
          { label: sysSlug, to: `/systemy/${sysSlug}` },
          { label: svcSlug, to: `/systemy/${sysSlug}/uslugi/${svcSlug}` },
          { label: epId },
        ]}
      >
        <ErrorNote
          label={error}
          onRetry={load}
          action={
            <LinkButton to={`/systemy/${sysSlug}/uslugi/${svcSlug}`}>
              {svcSlug || t("nav.systems")}
            </LinkButton>
          }
        />
      </Page>
    ) : null;
  const systemName = systems.find((s) => s.slug === sysSlug)?.name ?? sysSlug;
  return (
    <EndpointForm
      key={endpoint.id}
      endpoint={endpoint}
      sysSlug={sysSlug}
      isSoap={isSoap}
      onSaved={setEndpoint}
      crumbs={[
        { label: t("nav.systems"), to: "/systemy" },
        { label: systemName, to: `/systemy/${sysSlug}` },
        { label: svcSlug, to: `/systemy/${sysSlug}/uslugi/${svcSlug}` },
        { label: `${endpoint.method} ${endpoint.path}` },
      ]}
      onDeleted={() => navigate(`/systemy/${sysSlug}/uslugi/${svcSlug}`)}
    />
  );
}

function EndpointForm(props: {
  endpoint: Endpoint;
  sysSlug: string;
  isSoap: boolean;
  crumbs: Crumb[];
  onSaved: (endpoint: Endpoint) => void;
  onDeleted: () => void;
}) {
  const ep = props.endpoint;
  const readonly = Boolean(ep.readonly);
  const spec = (ep.spec ?? {}) as Spec;
  const value = { mode: "ok", ...((spec.fault ?? {}) as Partial<FaultValue>) } as FaultValue;
  const [method, setMethod] = useState(ep.method);
  const [path, setPath] = useState(ep.path);
  const [authHeader, setAuthHeader] = useState(spec.auth?.header ?? "");
  const [authExpected, setAuthExpected] = useState(spec.auth?.expected ?? "");
  const [delay, setDelay] = useState(spec.delay ?? "");
  const [successStatus, setSuccessStatus] = useState(String(spec.success?.status ?? 200));
  const [successBody, setSuccessBody] = useState(JSON.stringify(spec.success?.body ?? {}, null, 2));
  // SOAP: odpowiedź edytowana jako XML (elementy wewnątrz <operacjaResponse>), zapisywana jako pola JSON
  const [successXml, setSuccessXml] = useState(fieldsToXml(spec.success?.body ?? {}));
  const [negatives, setNegatives] = useState<NegativeRule[]>(
    Array.isArray(spec.negatives) ? (spec.negatives as NegativeRule[]) : [],
  );
  const [adv, setAdv] = useState<{ behavior: Obj | null; publish: Obj | null }>({
    behavior: (spec.behavior as Obj | undefined) ?? null,
    publish: (spec.publish as Obj | undefined) ?? null,
  });
  // widok JSON jest szkicem tekstu: formularz go odświeża, ręczna edycja aktualizuje formularz, gdy JSON jest poprawny
  const [advancedJson, setAdvancedJson] = useState(JSON.stringify(adv, null, 2));
  const [jsonBad, setJsonBad] = useState(false);
  const updateAdv = (next: { behavior: Obj | null; publish: Obj | null }) => {
    setAdv(next);
    setAdvancedJson(JSON.stringify(next, null, 2));
    setJsonBad(false);
  };
  const editJson = (text: string) => {
    setAdvancedJson(text);
    try {
      const parsed = JSON.parse(text) as { behavior?: Obj | null; publish?: Obj | null };
      setAdv({ behavior: parsed.behavior ?? null, publish: parsed.publish ?? null });
      setJsonBad(false);
    } catch {
      setJsonBad(true);
    }
  };
  const [error, setError] = useState("");
  const [copied, setCopied] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const params = [...path.matchAll(/\{(\w+)\}/g)].map((m) => m[1]);
  const save = async () => {
    let parsedBody: unknown = {};
    if (jsonBad) {
      setError(t("sys.badJson"));
      return;
    }
    if (props.isSoap) {
      try {
        parsedBody = xmlToFields(successXml);
      } catch {
        setError(t("sys.badXml"));
        return;
      }
    }
    try {
      if (!props.isSoap) parsedBody = JSON.parse(successBody);
    } catch {
      setError(t("sys.badJson"));
      return;
    }
    const newSpec: Spec = { ...spec };
    if (authHeader) newSpec.auth = { ...(spec.auth ?? {}), header: authHeader, expected: authExpected };
    else delete newSpec.auth;
    if (delay) newSpec.delay = delay;
    else delete newSpec.delay;
    newSpec.success = { status: Number(successStatus), body: parsedBody };
    for (const key of ["behavior", "publish"] as const) {
      if (adv[key] === null || adv[key] === undefined) delete newSpec[key];
      else newSpec[key] = adv[key];
    }
    if (negatives.length > 0) newSpec.negatives = normalizeRules(negatives);
    else delete newSpec.negatives;
    try {
      props.onSaved(
        await api<Endpoint>(`/api/endpoints/${ep.id}`, {
          method: "PUT",
          json: { method, path, spec: newSpec },
        }),
      );
      setError("");
    } catch (e) {
      setError(apiMessage(e));
    }
  };
  return (
    <Page
      title={t("sys.endpoint")}
      crumbs={props.crumbs}
      actions={
        <div className="flex items-center gap-2">
          {readonly && <Badge>{t("sys.readonly")}</Badge>}
          {readonly && ep.managed_object && (
            <LinkButton
              to={`/systemy/${props.sysSlug}/obiekty/${ep.managed_object}`}
              icon="objects"
            >
              {t("sys.object")}
            </LinkButton>
          )}
          {!readonly && (
            <>
              <Button variant="primary" icon="check" onClick={() => void save()}>
                {t("common.save")}
              </Button>
              <IconButton
                label={t("sys.deleteEndpoint")}
                icon="trash"
                variant="danger"
                onClick={() => setConfirmDelete(true)}
              />
            </>
          )}
        </div>
      }
    >
      {error && <ErrorNote label={error} />}
      <div className="grid gap-4">
        <Card title={t("sys.request")} collapsible storageKey={`endpoint.${ep.id}.request`}>
          <div className="grid gap-3">
            {!props.isSoap && (
              <ChipsSelect
                label={t("sys.method")}
                options={["GET", "POST", "PUT", "PATCH", "DELETE", "QUERY"]}
                value={method}
                disabled={readonly}
                onSelect={setMethod}
              />
            )}
            <Field
              label={props.isSoap ? t("sys.operation") : t("sys.path")}
              value={path}
              disabled={readonly}
              onChange={setPath}
            />
            <Field label={t("sys.authHeader")} value={authHeader} disabled={readonly} onChange={setAuthHeader} />
            <Field label={t("sys.authExpected")} value={authExpected} disabled={readonly} onChange={setAuthExpected} />
            <Field label={t("sys.delay")} value={delay} disabled={readonly} onChange={setDelay} />
            <p className="-mt-2 text-xs text-muted">{t("sys.delayHint")}</p>
          </div>
        </Card>
          <Card title={t("sys.response")} collapsible storageKey={`endpoint.${ep.id}.response`}>
            <div className="grid gap-3">
              <Field
                label={t("sys.status")}
                value={successStatus}
                number
                disabled={readonly}
                onChange={setSuccessStatus}
              />
              {props.isSoap && <p className="text-xs text-muted">{t("ep.xmlHint")}</p>}
              <Area
                label={props.isSoap ? t("ep.xmlBody") : t("sys.body")}
                value={props.isSoap ? successXml : successBody}
                disabled={readonly}
                onChange={props.isSoap ? setSuccessXml : setSuccessBody}
                rows={8}
              />
              {props.isSoap && (
                <div className="grid gap-1">
                  <span className="text-xs font-medium uppercase tracking-wide text-muted">{t("sys.xmlPreview")}</span>
                  <pre className="overflow-x-auto rounded-lg border border-line bg-raised p-3 text-xs">
                    {xmlPreview(path, successXml)}
                  </pre>
                </div>
              )}
            </div>
          </Card>
          <Card title={t("sys.catalog")} collapsible storageKey={`endpoint.${ep.id}.catalog`}>
            <p className="mb-2 text-sm text-muted">{t("sys.bindingHelp")}</p>
            <div className="flex flex-wrap gap-1">
              {[
                ...params.map((p) => `{{request.path.${p}}}`),
                "{{request.query.nazwa}}",
                "{{request.header.x-nazwa}}",
                "{{request.body.pole}}",
                "{{record.pole}}",
                "{{now}}",
                "{{uuid}}",
                "{{seq}}",
              ].map((b) => (
                <button
                  key={b}
                  type="button"
                  className="rounded-full border border-line bg-raised px-2 py-1 font-mono text-xs transition-colors hover:border-accent/60"
                  onClick={() => {
                    void navigator.clipboard.writeText(b);
                    setCopied(b);
                  }}
                >
                  {b}
                </button>
              ))}
            </div>
            {copied && (
              <p className="mt-2 text-xs text-muted">
                {t("sys.copied")}: <code>{copied}</code>
              </p>
            )}
          </Card>
          <NegativesCard rules={negatives} readonly={readonly} onChange={setNegatives} />
          <FaultCard
            scope={`endpoint.${ep.id}`}
            value={value}
            presets={(spec.fault as { presets?: FaultPresets } | undefined)?.presets}
            onChange={(p) =>
              void api<Endpoint>(`/api/endpoints/${ep.id}/fault`, {
                method: "PUT",
                // tylko tryb i zmienione pola: wartości trybu żyją w presetach po stronie API
                json: { mode: value.mode, ...p },
              })
                .then(props.onSaved)
                .catch((e: unknown) => setError(apiMessage(e)))
            }
          />
          <BehaviorCard
            epId={ep.id}
            path={path}
            behavior={adv.behavior}
            publish={adv.publish}
            readonly={readonly}
            onBehavior={(behavior) => updateAdv({ ...adv, behavior })}
            onPublish={(publish) => updateAdv({ ...adv, publish })}
          />
          <AdvancedOnly>
            <Card title={t("sys.advanced")} collapsible storageKey={`endpoint.${ep.id}.advanced`}>
              <Area
                label="behavior / publish"
                value={advancedJson}
                disabled={readonly}
                onChange={editJson}
                rows={10}
              />
              {jsonBad && <p className="mt-1 text-xs text-danger">{t("sys.badJson")}</p>}
            </Card>
          </AdvancedOnly>
      </div>
      {confirmDelete && (
        <ConfirmDialog
          title={t("sys.deleteEndpoint")}
          onCancel={() => setConfirmDelete(false)}
          onConfirm={() =>
            void api(`/api/endpoints/${ep.id}`, { method: "DELETE" })
              .then(props.onDeleted)
              .catch((e: unknown) => setError(apiMessage(e)))
          }
        />
      )}
    </Page>
  );
}


function xmlPreview(operation: string, xml: string): string {
  try {
    return soapPreview(operation, JSON.stringify(xmlToFields(xml)));
  } catch {
    return t("sys.badXml");
  }
}
