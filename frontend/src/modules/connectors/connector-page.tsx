/** Ekran łącznika `/lacznik/:slug`: nazwa, tablica „Wystawiasz” ↔ „System docelowy” z połączeniami
 * i ostrzeżenia. Zmiany zapisują się od razu (PATCH), bez osobnego przycisku zapisu. */

import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, apiMessage } from "../../shared/api";
import { downloadJson } from "../../shared/download";
import { t } from "../../shared/i18n";
import { Button, Card, ConfirmDialog, ErrorNote, Page, SwitchField, TextField } from "../design_system";
import { McpCard } from "../mcp";
import { Board } from "./board";
import { useConnector } from "./data";
import { SaferCard } from "./safer-card";
import type { Connector } from "./types";
import "./messages";

function Warnings(props: { conn: Connector }) {
  if (props.conn.warnings.length === 0) return null;
  return (
    <Card title={t("conn.warningsTitle")} count={props.conn.warnings.length}>
      <ul className="grid gap-1 text-sm">
        {props.conn.warnings.map((w, i) => (
          <li key={`${w.code}-${w.path}-${i}`} className="text-muted">
            {w.message}
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function ConnectorPage() {
  const { slug = "" } = useParams();
  const navigate = useNavigate();
  const { conn, error, setError, patch, saveServices, saveRoutes } = useConnector(slug);
  const [deleting, setDeleting] = useState(false);
  const duplicate = async () => {
    try {
      const copy = await api<Connector>(`/api/connectors/${slug}/duplicate`, { method: "POST" });
      navigate(`/lacznik/${copy.slug}`);
    } catch (e) {
      setError(apiMessage(e));
    }
  };
  const exportJson = async () => {
    try {
      const pkg = await api<unknown>(`/api/packages/connectors/${slug}/export`);
      downloadJson(`${slug}.connector.freerest.json`, pkg);
    } catch (e) {
      setError(apiMessage(e));
    }
  };
  const remove = async () => {
    setDeleting(false);
    try {
      await api(`/api/connectors/${slug}`, { method: "DELETE" });
      navigate("/lacznik");
    } catch (e) {
      setError(apiMessage(e));
    }
  };

  if (!conn) return <Page crumbs={[{ label: t("conn.title"), to: "/lacznik" }]}>{error && <ErrorNote label={error} />}</Page>;
  return (
    <Page
      title={conn.name}
      crumbs={[{ label: t("conn.title"), to: "/lacznik" }, { label: conn.name }]}
      actions={
        <>
          <SwitchField label={t("conn.enabled")} checked={conn.enabled} onChange={(v) => void patch({ enabled: v }).then(setError)} />
          <Button icon="download" onClick={() => void exportJson()}>
            {t("conn.export")}
          </Button>
          <Button icon="copy" onClick={() => void duplicate()}>
            {t("conn.duplicate")}
          </Button>
          <Button icon="trash" variant="ghost" ariaLabel={t("conn.delete")} onClick={() => setDeleting(true)}>
            {t("conn.delete")}
          </Button>
        </>
      }
    >
      <div className="grid gap-4">
        {error && <ErrorNote label={error} />}
        <Card>
          <div className="grid gap-3 sm:grid-cols-2">
            <TextField label={t("conn.name")} value={conn.name} onCommit={(name) => void patch({ name }).then(setError)} />
            <TextField label={t("conn.slug")} value={conn.slug} disabled onCommit={() => undefined} />
          </div>
        </Card>
        <Board conn={conn} onSave={saveServices} onRoutes={saveRoutes} onPatch={patch} />
        <SaferCard conn={conn} onPatch={patch} />
        <McpCard kind="connector" slug={conn.slug} watch={conn} suspended={!conn.enabled} />
        <Warnings conn={conn} />
      </div>
      {deleting && (
        <ConfirmDialog
          title={t("conn.deleteTitle")}
          message={`${conn.name}: ${t("conn.deleteMessage")}`}
          onConfirm={() => void remove()}
          onCancel={() => setDeleting(false)}
        />
      )}
    </Page>
  );
}
