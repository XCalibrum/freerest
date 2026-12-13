/** Edytor operacji `/lacznik/:slug/operacja/:opId` (B albo C): pola rodzaju, przykłady żądania i odpowiedzi
 * (z nich edytor mappingu bierze pola), błędy operacji i pola maskowane w przebiegach. */

import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { t } from "../../shared/i18n";
import { Badge, Button, Card, CopyText, ErrorNote, IconButton, LinkButton, Page, TextField } from "../design_system";
import { ConfigFields } from "./config-card";
import { jsonText, parseJson, useConnector } from "./data";
import { TargetTest } from "./target-extras";
import { findOp, KIND_LABEL, OPERATION_FIELDS, type ErrorDef, type Operation, type Side } from "./types";
import "./messages";

function JsonField(props: { label: string; value: unknown; onSave: (value: unknown) => void; onBad: () => void; hint?: string }) {
  return (
    <TextField
      label={props.label}
      value={jsonText(props.value)}
      multiline
      rows={6}
      hint={props.hint}
      onCommit={(text) => {
        const parsed = parseJson(text);
        if (parsed.ok) props.onSave(parsed.value);
        else props.onBad();
      }}
    />
  );
}

function ErrorsCard(props: { side: Side; soap: boolean; errors: ErrorDef[]; onSave: (errors: ErrorDef[]) => void; onBad: () => void; storageKey: string }) {
  const set = (i: number, patch: Partial<ErrorDef>) => props.onSave(props.errors.map((e, j) => (j === i ? { ...e, ...patch } : e)));
  const add = () =>
    props.onSave([...props.errors, { id: "", name: "", status: props.side === "exposed" ? "400" : "4xx", body: { error: { code: "", message: "" } } }]);
  return (
    <Card
      title={t(`conn.opErrors.${props.side}`)}
      subtitle={t(`conn.opErrors.${props.side}.hint`)}
      count={props.errors.length}
      collapsible
      storageKey={props.storageKey}
      actions={
        <Button icon="plus" onClick={add}>
          {t("conn.addError")}
        </Button>
      }
    >
      <ul className="grid gap-3">
        {props.errors.map((e, i) => (
          <li key={e.id || i} aria-label={`${t("conn.error")} ${e.name}`} className="grid gap-3 rounded-xl border border-line p-3">
            <div className="flex items-end gap-3">
              <div className="grid min-w-0 flex-1 gap-3 sm:grid-cols-3">
                <TextField label={t("conn.errorName")} value={e.name} onCommit={(name) => set(i, { name })} />
                <TextField label={t(props.side === "exposed" ? "conn.errorStatus" : "conn.errorWhen")} value={e.status} onCommit={(status) => set(i, { status })} />
                {props.soap && <TextField label={t("conn.err.fault")} value={e.fault_code ?? ""} onCommit={(fault_code) => set(i, { fault_code })} />}
              </div>
              <IconButton label={`${t("conn.removeError")} ${e.name}`} icon="trash" variant="danger" onClick={() => props.onSave(props.errors.filter((_, j) => j !== i))} />
            </div>
            <JsonField
              label={t("conn.errorBody")}
              value={e.body}
              hint={props.side === "exposed" ? t("conn.errorBody.hint") : undefined}
              onSave={(body) => set(i, { body })}
              onBad={props.onBad}
            />
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function OperationPage() {
  const { slug = "", opId = "" } = useParams();
  const navigate = useNavigate();
  const { conn, contract, error, saveServices } = useConnector(slug);
  const [saveError, setSaveError] = useState("");
  const crumbs = [
    { label: t("conn.title"), to: "/lacznik" },
    { label: conn?.name ?? slug, to: `/lacznik/${slug}` },
  ];
  if (!conn) return <Page crumbs={crumbs}>{error && <ErrorNote label={error} />}</Page>;
  const side: Side = findOp(conn.exposed.services, opId) ? "exposed" : "target";
  const services = side === "exposed" ? conn.exposed.services : conn.target.services;
  const found = findOp(services, opId);
  if (!found) return <Page crumbs={crumbs}><ErrorNote label={t("conn.noOperation")} /></Page>;
  const { service, op } = found;
  const bad = () => setSaveError(t("conn.badJson"));
  const save = async (next: Operation | null) => {
    const list = services.map((s) =>
      s.id === service.id ? { ...s, operations: s.operations.flatMap((o) => (o.id === op.id ? (next ? [next] : []) : [o])) } : s,
    );
    const message = await saveServices(side, list);
    setSaveError(message);
    if (!next && !message) navigate(`/lacznik/${slug}`);
  };
  const address = contract?.operations[op.id];
  const route = conn.routes.find((r) => r.exposed_op === op.id);
  const pathParams = [...String(op.path ?? "").matchAll(/\{([^}/]+)\}/g)].map((m) => m[1] ?? "");
  return (
    <Page
      title={op.name}
      subtitle={`${t(`conn.side.${side}`)} · ${service.name} (${KIND_LABEL[service.kind]})`}
      crumbs={[...crumbs, { label: op.name }]}
      actions={
        <>
          {route && (
            <LinkButton to={`/lacznik/${slug}/polaczenie/${op.id}`} icon="connector">
              {t("conn.openRoute")}
            </LinkButton>
          )}
          <Button variant="ghost" icon="trash" onClick={() => void save(null)}>
            {t("conn.removeOperation")}
          </Button>
        </>
      }
    >
      <div className="grid gap-4">
        {(error || saveError) && <ErrorNote label={error || saveError} />}
        <Card title={t("conn.operation")} collapsible storageKey={`conn.op.${op.id}.operation`}>
          <div className="grid gap-3">
            <TextField label={t("conn.operationName")} value={op.name} onCommit={(name) => void save({ ...op, name })} />
            <TextField
              label={t("conn.operationDescription")}
              value={op.description ?? ""}
              multiline
              rows={2}
              hint={t(`conn.operationDescription.${side}`)}
              onCommit={(description) => void save({ ...op, description: description.trim() })}
            />
            <ConfigFields cfg={op} fields={OPERATION_FIELDS[side][service.kind]} onSave={(o) => void save(o)} onBadJson={bad} />
            {address && (
              <div className="grid gap-1 border-t border-line pt-3 text-sm">
                <span className="text-xs font-medium uppercase tracking-wide text-muted">{t("conn.address")}</span>
                <span className="flex flex-wrap items-center gap-2">
                  {address.method && <Badge tone="green">{address.method}</Badge>}
                  <CopyText text={address.url ?? [address.bootstrap, address.topic ?? address.queue].filter(Boolean).join(" · ")} />
                </span>
                {address.auth && <CopyText text={`${address.auth.header}: ${address.auth.value}`} />}
              </div>
            )}
          </div>
        </Card>
        <Card title={t("conn.examples")} subtitle={t("conn.examples.hint")} collapsible storageKey={`conn.op.${op.id}.examples`}>
          <div className="grid gap-3 lg:grid-cols-2">
            <JsonField label={t("conn.exampleRequest")} value={op.request} onSave={(request) => void save({ ...op, request })} onBad={bad} />
            <JsonField label={t("conn.exampleResponse")} value={op.response} onSave={(response) => void save({ ...op, response })} onBad={bad} />
          </div>
          <div className="mt-3">
            <TextField
              label={t("conn.masked")}
              value={(op.masked ?? []).join(", ")}
              onCommit={(text) =>
                void save({
                  ...op,
                  masked: text
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean),
                })
              }
            />
          </div>
        </Card>
        <ErrorsCard side={side} soap={service.kind === "soap"} errors={op.errors} onSave={(errors) => void save({ ...op, errors })} onBad={bad} storageKey={`conn.op.${op.id}.errors`} />
        {side === "target" && (
          <Card title={t("conn.testOperation")}>
            <TargetTest slug={slug} opId={op.id} sample={op.request} pathParams={pathParams} />
          </Card>
        )}
      </div>
    </Page>
  );
}
