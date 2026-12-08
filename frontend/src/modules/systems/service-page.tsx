/** Ekran usługi: jedna kolumna zwijanych sekcji — konfiguracja (nazwa, opis, opóźnienie), stan działania,
 * endpointy i tester. Typ (REST/SOAP) ustala się przy tworzeniu, tu jest tylko pokazany. */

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
  IconButton,
  LinkButton,
  Page,
  Row,
  RowList,
  SwitchField,
  TextField,
} from "../design_system";
import { FaultCard, type FaultMode, type FaultValue } from "./fault-card";
import { Tester } from "./tester";
import { useSystems } from ".";
import type { Endpoint, Service } from ".";

registerMessages({
  "svc.name": "Nazwa (część adresu)",
  "svc.typeLocked": "Typ ustala się przy tworzeniu usługi.",
});

export function ServiceDetailPage() {
  const { sysSlug, svcSlug } = useParams();
  const [service, setService] = useState<Service | null>(null);
  const [endpoints, setEndpoints] = useState<Endpoint[]>([]);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  const { systems } = useSystems();
  const fail = (e: unknown) => setError(apiMessage(e));
  const load = () => {
    if (!sysSlug || !svcSlug) return;
    void api<Service[]>(`/api/systems/${sysSlug}/services`)
      .then((list) => setService(list.find((s) => s.slug === svcSlug) ?? null))
      .catch(fail);
  };
  useEffect(() => {
    if (service?.slug !== svcSlug) load();
  }, [sysSlug, svcSlug]);
  const reloadEndpoints = () => {
    if (service) void api<Endpoint[]>(`/api/services/${service.id}/endpoints`).then(setEndpoints).catch(fail);
  };
  useEffect(reloadEndpoints, [service?.id]);
  const patch = async (body: Partial<Service>) => {
    if (!service) return;
    try {
      const saved = await api<Service>(`/api/services/${service.id}`, { method: "PUT", json: body });
      setService(saved);
      setError("");
      // nazwa jest w adresie ekranu: po zmianie ekran przechodzi pod nowy adres
      if (saved.slug !== svcSlug) navigate(`/systemy/${sysSlug}/uslugi/${saved.slug}`, { replace: true });
    } catch (e) {
      fail(e);
    }
  };
  const setFault = async (p: Partial<FaultValue> & { error_template?: string }) => {
    if (!service) return;
    const body: Record<string, unknown> = {};
    if (p.error_template !== undefined) body.error_template = p.error_template;
    if (p.mode) body.fault_mode = p.mode;
    if (p.status !== undefined) body.fault_status = p.status;
    if (p.code !== undefined) body.fault_code = p.code;
    if (p.message !== undefined) body.fault_message = p.message;
    if (p.delay !== undefined) body.fault_delay = p.delay;
    if (p.body !== undefined) body.fault_body = p.body;
    try {
      setService(await api<Service>(`/api/services/${service.id}/fault`, { method: "PUT", json: body }));
      setError("");
    } catch (e) {
      fail(e);
    }
  };
  const epUrl = (id?: string) => `/systemy/${sysSlug}/uslugi/${svcSlug}/endpointy/${id ?? "nowy"}`;
  const addEndpoint = async () => {
    if (!service) return;
    let created: Endpoint;
    try {
      created = await api<Endpoint>(`/api/services/${service.id}/endpoints`, {
        method: "POST",
        json: { method: "POST", path: "/nowy", spec: { success: { status: 200, body: {} } } },
      });
    } catch (e) {
      fail(e);
      return;
    }
    navigate(epUrl(created.id));
  };
  if (!service || !sysSlug || !svcSlug)
    return error ? (
      <Page
        title={svcSlug ?? t("sys.endpoint")}
        crumbs={[
          { label: t("nav.systems"), to: "/systemy" },
          { label: sysSlug ?? "", to: `/systemy/${sysSlug}` },
          { label: svcSlug ?? "" },
        ]}
      >
        <ErrorNote
          label={error}
          onRetry={load}
          action={
            <LinkButton to={`/systemy/${sysSlug}`}>{sysSlug ?? t("nav.systems")}</LinkButton>
          }
        />
      </Page>
    ) : null;
  const systemName = systems.find((s) => s.slug === sysSlug)?.name ?? sysSlug;
  const readonly = Boolean(service.readonly);
  return (
    <Page
      crumbs={[
        { label: t("nav.systems"), to: "/systemy" },
        { label: systemName, to: `/systemy/${sysSlug}` },
        { label: service.slug },
      ]}
      actions={
        <div className="flex items-center gap-2">
          {readonly && <Badge>{t("sys.readonly")}</Badge>}
          {readonly && service.managed_object && (
            <LinkButton
              to={`/systemy/${sysSlug}/obiekty/${service.managed_object}`}
              icon="objects"
            >
              {t("sys.object")}
            </LinkButton>
          )}
          {!readonly && (
            <>
              <Button
                variant="danger"
                onClick={() =>
                  void api(`/api/services/${service.id}`, { method: "DELETE" })
                    .then(() => navigate(`/systemy/${sysSlug}`))
                    .catch(fail)
                }
              >
                {t("sys.deleteService")}
              </Button>
            </>
          )}
        </div>
      }
    >
      {error && <ErrorNote label={error} onRetry={load} />}
      <div className="grid gap-4">
        <Card title={t("sys.settings")} collapsible storageKey={`service.${svcSlug}.settings`}>
          <div className="grid gap-2">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="text-xs font-medium uppercase tracking-wide text-muted">{t("sys.type")}</span>
              <Badge tone={service.type === "soap" ? "violet" : "blue"}>{service.type.toUpperCase()}</Badge>
              <span className="text-xs text-muted">{t("svc.typeLocked")}</span>
            </div>
            <TextField
              label={t("svc.name")}
              value={service.slug}
              disabled={readonly}
              onCommit={(v) => void patch({ slug: v })}
            />
            <TextField
              label={t("sys.description")}
              value={service.description}
              multiline
              disabled={readonly}
              onCommit={(v) => void patch({ description: v })}
            />
            <SwitchField
              label={t("sys.authFault")}
              checked={service.auth_fault_enabled}
              disabled={readonly}
              onChange={(v) => void patch({ auth_fault_enabled: v })}
            />
            <TextField
              label={t("sys.delay")}
              value={service.delay}
              disabled={readonly}
              hint={t("sys.delayHint")}
              onCommit={(v) => void patch({ delay: v })}
            />
            {service.type === "rest" && (
              <TextField
                label={t("sys.errorTemplate")}
                value={service.error_template ?? ""}
                multiline
                rows={4}
                hint={t("sys.errorTemplateHint")}
                onCommit={(v) => void setFault({ error_template: v })}
              />
            )}
          </div>
        </Card>
        <FaultCard
          scope={`service.${svcSlug}`}
          value={{
            mode: (service.fault_mode ?? (service.fault_enabled ? "unavailable" : "ok")) as FaultMode,
            status: service.fault_status,
            code: service.fault_code,
            message: service.fault_message,
            delay: service.fault_delay ?? "",
            body: service.fault_body ?? "",
          }}
          presets={service.fault_presets}
          onChange={(p) => void setFault(p)}
        />
        <Card
          title={t("sys.endpoints")}
          count={endpoints.length}
          collapsible
          storageKey={`service.${svcSlug}.endpoints`}
          noPadding
          actions={
            !readonly ? (
              <Button icon="plus" onClick={() => void addEndpoint()}>
                {t("sys.addEndpoint")}
              </Button>
            ) : undefined
          }
        >
          {endpoints.length === 0 ? (
            <EmptyState label={t("common.empty")} icon="systems" />
          ) : (
            <RowList>
              {endpoints.map((e) => (
                <Row
                  key={e.id}
                  title={
                    <span className="flex items-center gap-2">
                      <Badge tone={service.type === "soap" ? "violet" : "blue"}>
                        {service.type === "soap" ? "op" : e.method}
                      </Badge>
                      <code>{e.path}</code>
                    </span>
                  }
                  to={epUrl(e.id)}
                  actions={
                    !readonly && !e.readonly ? (
                      <IconButton
                        label={t("sys.deleteEndpoint")}
                        icon="trash"
                        variant="danger"
                        onClick={() =>
                          void api(`/api/endpoints/${e.id}`, { method: "DELETE" })
                            .then(reloadEndpoints)
                            .catch(fail)
                        }
                      />
                    ) : undefined
                  }
                />
              ))}
            </RowList>
          )}
        </Card>
        <Tester
          sysSlug={sysSlug}
          svcSlug={svcSlug}
          service={service}
          endpoints={endpoints}
        />
      </div>
    </Page>
  );
}
