/** To, co przenosi się do innego systemu: konfiguracja klienta i komplet informacji jako tekst. */

import { t } from "../../shared/i18n";
import type { McpServer } from ".";

const headerMap = (server: McpServer) => Object.fromEntries(server.headers.map((h) => [h.name, h.values[0] ?? ""]));

export function clientConfig(slug: string, server: McpServer): string {
  const entry = {
    type: "http",
    url: server.url,
    ...(server.headers.length ? { headers: headerMap(server) } : {}),
  };
  return JSON.stringify({ mcpServers: { [`freerest-${slug}`]: entry } }, null, 2);
}

/** Samodzielny opis serwera: tylko włączone usługi i kanały. */
export function handover(slug: string, server: McpServer): string {
  const tools = server.groups
    .filter((g) => g.enabled)
    .flatMap((g) => g.tools.map((tool) => `- ${tool.name}: ${tool.description}`));
  const headers = server.headers.map(
    (h) => `- ${h.name}: ${h.values[0] ?? ""}${h.values.length > 1 ? ` (${t("mcp.otherValues")}: ${h.values.slice(1).join(", ")})` : ""}`,
  );
  return [
    `${t("mcp.title")} freerest-${slug}`,
    `${t("mcp.url")}: ${server.url}`,
    `${t("mcp.transport")}: Streamable HTTP`,
    ...(headers.length ? ["", `${t("mcp.headers")}:`, ...headers] : []),
    "",
    `${t("mcp.config")}:`,
    clientConfig(slug, server),
    "",
    `${t("mcp.tools")} (${tools.length}):`,
    ...tools,
  ].join("\n");
}

/** Schowek działa tylko na https i localhost. Pod adresem `http://komputer:5190` zostaje starsza metoda. */
export async function copy(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard) {
      await navigator.clipboard.writeText(text);
      return true;
    }
    const area = document.createElement("textarea");
    area.value = text;
    document.body.appendChild(area);
    area.select();
    const done = document.execCommand("copy");
    area.remove();
    return done;
  } catch {
    return false;
  }
}
