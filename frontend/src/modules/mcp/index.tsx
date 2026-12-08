/** Karta „Serwer MCP” systemu i łącznika: włącznik, adres, konfiguracja klienta i wybór usług (D41).
 * `watch` to dane ekranu: po ich zmianie lista narzędzi czyta się od nowa. */

import { useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { t } from "../../shared/i18n";
import { Badge, Button, Card, Row, RowList, SwitchField } from "../design_system";
import { Handover } from "./handover-view";
import "./messages";

export { clientConfig, handover } from "./handover";
export { McpServersList } from "./servers-list";

export type McpKind = "system" | "connector";
export type McpGroup = {
  key: string;
  label: string;
  kind: string;
  enabled: boolean;
  tools: { name: string; description: string }[];
};
export type McpServer = {
  enabled: boolean;
  url: string;
  /** usługi i kanały: każdy można osobno wyłączyć */
  groups: McpGroup[];
  /** nagłówki wystawionych narzędzi z oczekiwanymi wartościami (więcej niż jedna, gdy endpointy się różnią) */
  headers: { name: string; values: string[] }[];
};

export function McpCard(props: { kind: McpKind; slug: string; watch?: unknown; suspended?: boolean }) {
  const [server, setServer] = useState<McpServer | null>(null);
  const [error, setError] = useState("");
  const load = () =>
    api<McpServer>(`/api/mcp/${props.kind}/${props.slug}`)
      .then((data) => {
        setServer(Array.isArray(data?.groups) ? data : null);
        setError("");
      })
      .catch((e: unknown) => setError(apiMessage(e)));
  useEffect(() => {
    void load();
  }, [props.kind, props.slug, props.watch]);

  const save = async (json: { mcp_enabled?: boolean; mcp_excluded?: string[] }) => {
    const system = props.kind === "system";
    try {
      await api(`/api/${system ? "systems" : "connectors"}/${props.slug}`, {
        method: system ? "PUT" : "PATCH",
        json,
      });
      await load();
    } catch (e) {
      setError(apiMessage(e));
    }
  };

  /** Ustawia włączone grupy. Stan zmienia się od razu, żeby szybkie kliknięcia się nie nadpisały. */
  const choose = (enabled: (group: McpGroup) => boolean) => {
    if (!server) return;
    const groups = server.groups.map((g) => ({ ...g, enabled: enabled(g) }));
    setServer({ ...server, groups });
    void save({ mcp_excluded: groups.filter((g) => !g.enabled).map((g) => g.key) });
  };

  return (
    <Card title={t("mcp.title")} subtitle={t("mcp.hint")} collapsible storageKey={`mcp.${props.kind}.${props.slug}`}>
      {error && <p className="text-sm text-danger">{error}</p>}
      {server && (
        <div className="grid gap-3">
          <SwitchField
            label={t("mcp.enabled")}
            hint={t("mcp.openAccess")}
            checked={server.enabled}
            onChange={(v) => void save({ mcp_enabled: v })}
          />
          {server.enabled && props.suspended && <p className="text-sm text-danger">{t("mcp.suspended")}</p>}
          {server.enabled && <Handover slug={props.slug} server={server} />}
          {server.groups.length === 0 ? (
            <p className="text-sm text-muted">{t("mcp.noTools")}</p>
          ) : (
            <div className="grid gap-1">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="mr-auto text-sm font-medium">
                  {`${t("mcp.services")} (${server.groups.filter((g) => g.enabled).length}/${server.groups.length})`}
                </h3>
                <Button variant="ghost" onClick={() => choose(() => true)}>
                  {t("mcp.all")}
                </Button>
                <Button variant="ghost" onClick={() => choose(() => false)}>
                  {t("mcp.none")}
                </Button>
              </div>
              <RowList>
                {server.groups.map((group) => (
                  <Row
                    key={group.key}
                    title={group.label}
                    subtitle={group.tools.map((tool) => tool.name).join(", ")}
                    actions={
                      <span className="flex items-center gap-2">
                        <Badge>{group.kind}</Badge>
                        <SwitchField
                          label={`${t("mcp.expose")} ${group.label}`}
                          labelVisible={false}
                          checked={group.enabled}
                          onChange={(v) => choose((g) => (g.key === group.key ? v : g.enabled))}
                        />
                      </span>
                    }
                  />
                ))}
              </RowList>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
