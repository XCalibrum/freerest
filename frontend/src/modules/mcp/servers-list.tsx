/** Wiersz „MCP” karty wbudowanych serwerów w Ustawieniach: włączone serwery systemów i łączników z adresami.
 * Zwraca parę `dt`/`dd` do listy karty. Włącza się je na ekranie systemu albo łącznika. */

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, apiMessage } from "../../shared/api";
import { t } from "../../shared/i18n";
import { CopyText } from "../design_system";
import type { McpKind, McpServer } from ".";
import "./messages";

type Owner = { slug: string; name: string; mcp_enabled?: boolean; enabled?: boolean };
type Entry = { path: string; name: string; url: string };

async function enabledServers(): Promise<Entry[]> {
  const of = async (kind: McpKind, list: string, page: string) => {
    const rows = await api<Owner[]>(list);
    // wyłączony łącznik nie odpowiada na MCP, więc go tu nie ma
    const on = (Array.isArray(rows) ? rows : []).filter((r) => r.mcp_enabled && r.enabled !== false);
    return Promise.all(
      on.map(async (r) => ({
        path: `${page}/${r.slug}`,
        name: r.name,
        url: (await api<McpServer>(`/api/mcp/${kind}/${r.slug}`)).url,
      })),
    );
  };
  const found = await Promise.all([
    of("system", "/api/systems", "/systemy"),
    of("connector", "/api/connectors", "/lacznik"),
  ]);
  return found.flat();
}

export function McpServersList() {
  const [servers, setServers] = useState<Entry[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    enabledServers()
      .then(setServers)
      .catch((e: unknown) => setError(apiMessage(e)));
  }, []);

  let body;
  if (error) body = <span className="text-danger">{error}</span>;
  else if (!servers) body = <span className="text-muted">…</span>;
  else if (!servers.length) body = <span className="text-muted">{t("mcp.noServers")}</span>;
  else
    body = (
      <ul className="grid gap-1">
        {servers.map((s) => (
          <li key={s.path} className="flex min-w-0 flex-wrap items-center gap-x-2">
            <Link to={s.path} className="underline">
              {s.name}
            </Link>
            <CopyText text={s.url} />
          </li>
        ))}
      </ul>
    );
  return (
    <>
      <dt className="self-start text-muted">MCP</dt>
      <dd className="min-w-0">{body}</dd>
    </>
  );
}
