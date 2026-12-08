/** Ekran systemu: na górze konfiguracja (nazwa, nazwa API, opis), niżej kontrakt (co freerest wystawia: REST, SOAP,
 * tematy, kolejki — z pełnymi adresami), dane (obiekty) i kto się łączy. Jedna kolumna zwijanych sekcji;
 * nazwy nie powtarzamy w nagłówku: nazwa API to klucz w ścieżce, a zmiana nazwy API przenosi wszystkie adresy. */

import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, apiMessage } from "../../shared/api";
import { t } from "../../shared/i18n";
import {
  Area,
  Badge,
  Button,
  Card,
  ConfirmDialog,
  ErrorNote,
  Field,
  IconButton,
  LinkButton,
  Modal,
  Page,
  Row,
  RowList,
  TextField,
} from "../design_system";
import { CHANNEL_TONE } from "../folders";
import { McpCard } from "../mcp";
import type { Access, ActivityItem, SystemDef } from ".";
import { ChannelSections, RestSoapSections, type AddKind } from "./exposure";
import { downloadJson } from "../../shared/download";
import { ClientChannelsCard } from "./client-channels";
import { SystemObjectsCard } from "./objects-card";

const ACTIVITY_REFRESH_MS = 5000;
const ACTIVITY_PAGE = 10;

export function SystemDetailPage() {
  const { sysSlug } = useParams();
  const navigate = useNavigate();
  const [system, setSystem] = useState<SystemDef | null>(null);
  const [access, setAccess] = useState<Access | null>(null);
  const [activity, setActivity] = useState<ActivityItem[]>([]);
  const [activityLoaded, setActivityLoaded] = useState(0);
  const [activityMore, setActivityMore] = useState(false);
  const [error, setError] = useState("");
  // „+” przy sekcji REST/SOAP/Tematy/Kolejki: jedno okno, rodzaj wynika z sekcji
  const [adding, setAdding] = useState<AddKind | null>(null);
  const [newSlug, setNewSlug] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [exportName, setExportName] = useState("");
  const [exportDescription, setExportDescription] = useState("");
  const fail = (e: unknown) => setError(apiMessage(e));
  // „Kto się łączy” ma pagination po ACTIVITY_PAGE wiersze (limit/offset w API), żeby karta nie rosła bez końca
  const fetchActivity = (offset: number, limit: number) =>
    api<ActivityItem[]>(`/api/systems/${sysSlug}/activity?limit=${limit}&offset=${offset}`)
      .then((a) => (Array.isArray(a) ? a : []))
      .catch(() => [] as ActivityItem[]);
  const refreshActivity = async (rows: number) => {
    const a = await fetchActivity(0, rows);
    setActivity(a);
    setActivityLoaded(rows);
    setActivityMore(a.length >= rows);
  };
  const loadMoreActivity = async () => {
    const offset = activityLoaded;
    const a = await fetchActivity(offset, ACTIVITY_PAGE);
    setActivity((cur) => [...cur, ...a]);
    setActivityLoaded(offset + ACTIVITY_PAGE);
    setActivityMore(a.length >= ACTIVITY_PAGE);
  };
  const load = () => {
    if (!sysSlug) return;
    void api<SystemDef>(`/api/systems/${sysSlug}`).then(setSystem).catch(fail);
    void api<Access>(`/api/systems/${sysSlug}/access`).then(setAccess).catch(fail);
    void refreshActivity(ACTIVITY_PAGE);
  };
  useEffect(load, [sysSlug]);
  // „Kto się łączy” odświeża się samo co kilka sekund (bez przycisku), tylko gdy karta jest widoczna;
  // okno widocznych wierszy (łącznie z „Pokaż więcej”) zostaje
  useEffect(() => {
    if (!sysSlug) return;
    const timer = setInterval(() => {
      if (document.visibilityState === "hidden") return;
      void refreshActivity(Math.max(activityLoaded, ACTIVITY_PAGE));
    }, ACTIVITY_REFRESH_MS);
    return () => clearInterval(timer);
  }, [sysSlug, activityLoaded]);
  // nie ma czego pokazać bez systemu: ekran mówi, czemu jest pusty, zamiast być pustym
  if (!system)
    return error ? (
      <Page
        title={sysSlug ?? t("nav.systems")}
        crumbs={[{ label: t("nav.systems"), to: "/systemy" }, { label: sysSlug ?? "" }]}
      >
        <ErrorNote
          label={error}
          onRetry={load}
          action={<LinkButton to="/systemy">{t("nav.systems")}</LinkButton>}
        />
      </Page>
    ) : null;
  const post = async (path: string, json: unknown, after: () => void) => {
    try {
      await api(path, { method: "POST", json });
      setError("");
    } catch (e) {
      fail(e);
      return;
    }
    after();
    load();
  };
  const patch = async (body: Partial<Pick<SystemDef, "name" | "description" | "slug">>) => {
    try {
      const out = await api<SystemDef>(`/api/systems/${system.slug}`, { method: "PUT", json: body });
      setError("");
      setSystem(out);
      // nazwa API to klucz w adresie: po jej zmianie ekran wchodzi pod nowy adres
      if (out.slug !== sysSlug) navigate(`/systemy/${out.slug}`);
    } catch (e) {
      fail(e);
    }
  };
  const apiBase = access?.api_base ?? window.location.origin;
  const addTitle: Record<AddKind, string> = {
    rest: t("sys.addRest"),
    soap: t("sys.addSoap"),
    kafka: t("sys.addTopic"),
    rabbit: t("sys.addQueue"),
  };
  const addLabel: Record<AddKind, string> = {
    rest: t("sys.serviceName"),
    soap: t("sys.serviceName"),
    kafka: t("sys.topicName"),
    rabbit: t("sys.queueName"),
  };
  const submitAdd = () => {
    const name = newSlug.trim();
    if (!adding || !name) return;
    const done = () => {
      setNewSlug("");
      setAdding(null);
    };
    if (adding === "rest" || adding === "soap")
      void post(`/api/systems/${system.slug}/services`, { slug: name, type: adding }, done);
    else void post(adding === "kafka" ? "/api/topics" : "/api/queues", { slug: name, system: system.slug }, done);
  };
  const openAdd = (kind: AddKind) => {
    setNewSlug("");
    setAdding(kind);
  };
  const exportSystem = async () => {
    try {
      const pkg = await api<Record<string, unknown> & { system?: Record<string, unknown> }>(
        `/api/packages/${system.slug}/export`,
      );
      const name = exportName.trim() || system.name;
      pkg.system = { ...(pkg.system ?? {}), name, description: exportDescription };
      downloadJson(`${system.slug}.freerest.json`, pkg);
      setExporting(false);
      setError("");
    } catch (e) {
      fail(e);
    }
  };
  return (
    <Page
      crumbs={[{ label: t("nav.systems"), to: "/systemy" }, { label: system.name }]}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <Button
            icon="download"
            onClick={() => {
              setExportName(system.name);
              setExportDescription(system.description);
              setExporting(true);
            }}
          >
            {t("sys.export")}
          </Button>
          <IconButton
            label={t("sys.deleteSystem")}
            icon="trash"
            variant="danger"
            onClick={() => setConfirmDelete(true)}
          />
        </div>
      }
    >
      {error && <ErrorNote label={error} onRetry={load} />}
      <div className="grid gap-4">
        <Card title={t("sys.settings")} collapsible storageKey={`system.${system.slug}.settings`}>
          <div className="grid gap-2">
            <TextField label={t("sys.name")} value={system.name} onCommit={(v) => void patch({ name: v })} />
            <TextField label={t("sys.apiName")} value={system.slug} onCommit={(v) => void patch({ slug: v })} />
            <TextField
              label={t("sys.description")}
              value={system.description}
              multiline
              onCommit={(v) => void patch({ description: v })}
            />
          </div>
        </Card>

        <section className="grid gap-3">
          {access && (
            <RestSoapSections access={access} sysSlug={system.slug} apiBase={apiBase} onAdd={openAdd} />
          )}
          {access && (
            <ChannelSections access={access} sysSlug={system.slug} apiBase={apiBase} onAdd={openAdd} />
          )}
        </section>

        <McpCard kind="system" slug={system.slug} watch={access} />

        <ClientChannelsCard sysSlug={system.slug} onAttached={load} />

        <SystemObjectsCard sysSlug={system.slug} onChanged={load} />

        <Card
          title={t("sys.activity")}
          subtitle={t("sys.activityHint")}
          collapsible
          storageKey={`system.${system.slug}.activity`}
          noPadding
        >
          {activity.length === 0 ? (
            <p className="p-4 text-sm text-muted">{t("sys.noActivity")}</p>
          ) : (
            <>
              <RowList>
                {activity.map((a) => (
                  <Row
                    key={`${a.at}-${a.kind}-${a.target}-${a.client}`}
                    title={a.target}
                    subtitle={`${a.client} · ${new Date(a.at).toLocaleString()}`}
                    actions={
                      <span className="flex items-center gap-1">
                        {a.status !== null && <Badge>{a.status}</Badge>}
                        <Badge tone={CHANNEL_TONE[a.kind.split("-")[0]] ?? "neutral"}>{a.kind}</Badge>
                      </span>
                    }
                  />
                ))}
              </RowList>
              {activity.length >= ACTIVITY_PAGE && activityMore && (
                <div className="flex justify-center border-t border-line p-3">
                  <Button onClick={() => void loadMoreActivity()}>{t("sys.activityMore")}</Button>
                </div>
              )}
            </>
          )}
        </Card>
      </div>
      {adding && (
        <Modal
          title={addTitle[adding]}
          submitLabel={addTitle[adding]}
          onClose={() => setAdding(null)}
          onSubmit={submitAdd}
        >
          <Field label={addLabel[adding]} value={newSlug} onChange={setNewSlug} />
          {error && <p className="text-sm text-danger">{error}</p>}
        </Modal>
      )}
      {exporting && (
        <Modal
          title={t("sys.export")}
          submitLabel={t("sys.export")}
          onClose={() => setExporting(false)}
          onSubmit={() => void exportSystem()}
        >
          <p className="text-sm text-muted">{t("sys.exportHint")}</p>
          <Field label={t("sys.exportName")} value={exportName} onChange={setExportName} />
          <Area label={t("sys.exportDescription")} value={exportDescription} onChange={setExportDescription} rows={4} />
          {error && <p className="text-sm text-danger">{error}</p>}
        </Modal>
      )}
      {confirmDelete && (
        <ConfirmDialog
          title={t("sys.deleteSystem")}
          message={t("sys.deleteSystemConfirm")}
          onCancel={() => setConfirmDelete(false)}
          onConfirm={() =>
            void api(`/api/systems/${system.id}`, { method: "DELETE" })
              .then(() => navigate("/systemy"))
              .catch(fail)
          }
        />
      )}
    </Page>
  );
}
