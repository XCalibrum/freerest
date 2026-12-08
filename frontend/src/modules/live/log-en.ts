/** Tłumaczenie treści zdarzeń brokerów w ekranie Na żywo (PL → EN).
 * Backend loguje po polsku (język źródłowy), a język UI zna tylko przeglądarka, więc znane
 * frazy zamieniamy w warstwie UI. Nieznany tekst zostaje po polsku (fallback jak w i18n). */

import { getLang } from "../../shared/i18n";

/** Pary fraz PL → EN, od najdłuższych; cudzysłowy polskie zamieniane ogólnie na końcu. */
const LOG_EN: ReadonlyArray<readonly [string, string]> = [
  ["Nowe połączenie: ", "New connection: "],
  ["Klient się rozłączył", "Client disconnected"],
  ["klient bez client.id", "client without client.id"],
  ["Zamykam połączenie: ", "Closing connection: "],
  ["Nieobsługiwane API ", "Unsupported API "],
  ["nieobsługiwane API ", "unsupported API "],
  ["(klient ", "(client "],
  ["zła długość ramki ", "bad frame length "],
  ["błąd serwera: ", "server error: "],
  ["Serwer tematów nie wystartował: ", "Topic server failed to start: "],
  ["Serwer tematów ", "Topic server "],
  ["AMQP nie wystartował: ", "AMQP failed to start: "],
  ["słucha na ", "listening on "],
  ["Błąd połączenia: ", "Connection error: "],
  ["błąd połączenia", "connection error"],
  ["Brak heartbeatu klienta — zamykam połączenie", "No client heartbeat, closing connection"],
  ["Odmowa logowania użytkownika „", "Login refused for user \""],
  ["użytkownik ", "user "],
  [" s)", "s)"],
  ["Połączono: ", "Connected: "],
  [" niepotwierdzonych wróciło do kolejek", " unacknowledged returned to queues"],
  ["Rozłączono ", "Disconnected "],
  ["Publikacja odrzucona: ", "Publish rejected: "],
  ["Brak trasy: exchange ", "No route: exchange "],
  ["klucz ", "key "],
  [" — komunikat porzucony", ", message dropped"],
  [" — porzucony (brak DLX)", ", dropped (no DLX)"],
  ["Komunikat martwy (", "Dead letter ("],
  ["(domyślny)", "(default)"],
  ["Kolejka „", "Queue \""],
  [" jest niedostępna.", " is unavailable."],
  ["bez requeue → DLX/odrzucenie", "no requeue → DLX/reject"],
  ["(ponownie)", "(redelivered)"],
  ["grupa ", "group "],
  ["generacja ", "generation "],
  [", lider", ", leader"],
  [", członek", ", member"],
  ["„", "\""],
  ["”", "\""],
];

/** Treść zdarzenia brokera w języku UI; po polsku (albo przy pustej treści) bez zmian. */
export function tLogMessage(message: string): string {
  if (!message || getLang() !== "en") return message;
  let out = message;
  for (const [pl, en] of LOG_EN) out = out.split(pl).join(en);
  return out;
}
