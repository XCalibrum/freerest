/** Teksty modułu mcp (PL i EN). */

import { registerMessages } from "../../shared/i18n";

const PL: Record<string, string> = {
  "mcp.title": "Serwer MCP",
  "mcp.noServers": "Brak włączonych serwerów. Włącza się je na ekranie systemu albo łącznika (karta „Serwer MCP”).",
  "mcp.hint": "Narzędzia dla agentów AI",
  "mcp.enabled": "Udostępnij jako serwer MCP",
  "mcp.openAccess": "Włączony serwer może wywołać każdy, kto ma dostęp do tego adresu w sieci.",
  "mcp.suspended": "Łącznik jest wyłączony, więc serwer MCP nie odpowiada.",
  "mcp.url": "Adres",
  "mcp.config": "Konfiguracja klienta",
  "mcp.copyConfig": "Kopiuj konfigurację",
  "mcp.copyAll": "Kopiuj komplet informacji",
  "mcp.preview": "Podgląd informacji do przekazania",
  "mcp.transport": "Transport",
  "mcp.headers": "Nagłówki",
  "mcp.otherValues": "inne endpointy",
  "mcp.tools": "Narzędzia",
  "mcp.services": "Wystawiane usługi i kanały",
  "mcp.expose": "Wystaw",
  "mcp.all": "Włącz wszystkie",
  "mcp.none": "Wyłącz wszystkie",
  "mcp.noTools": "Brak narzędzi do wystawienia.",
};

const EN: Record<string, string> = {
  "mcp.title": "MCP server",
  "mcp.noServers": "No servers enabled. Turn one on from a system or connector screen (the “MCP server” card).",
  "mcp.hint": "Tools for AI agents",
  "mcp.enabled": "Expose as an MCP server",
  "mcp.openAccess": "Anyone who can reach this address on the network can call an enabled server.",
  "mcp.suspended": "The connector is disabled, so the MCP server does not respond.",
  "mcp.url": "Address",
  "mcp.config": "Client configuration",
  "mcp.copyConfig": "Copy configuration",
  "mcp.copyAll": "Copy all details",
  "mcp.preview": "Preview of the details to hand over",
  "mcp.transport": "Transport",
  "mcp.headers": "Headers",
  "mcp.otherValues": "other endpoints",
  "mcp.tools": "Tools",
  "mcp.services": "Exposed services and channels",
  "mcp.expose": "Expose",
  "mcp.all": "Enable all",
  "mcp.none": "Disable all",
  "mcp.noTools": "No tools to expose.",
};

registerMessages(PL, EN);
