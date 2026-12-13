/** Teksty UI: klucz → tekst w języku interfejsu (polski albo angielski). Klucze w formie `<obszar>.<nazwa>`.
 * Moduły rejestrują teksty polskie (`registerMessages`), angielskie są w `i18n-en.ts`. Brak tłumaczenia
 * angielskiego = tekst polski. Język wybiera się w Ustawieniach i pamięta w przeglądarce. */

import { useSyncExternalStore } from "react";
import { EN } from "./i18n-en";

export type Lang = "pl" | "en";
export const LANGS: Lang[] = ["pl", "en"];
const LANG_KEY = "freerest.lang";

const messages: Record<string, string> = {
  "settings.language": "Język / Language",
  "about.title": "O programie",
  "about.history": "Historia zmian",
  "about.provider": "Dostarczone przez",
  "about.license": "Licencja",
  "app.logo": "freerest",
  "nav.menu": "Menu",
  "nav.open": "Otwórz menu",
  "nav.close": "Zamknij menu",
  "nav.expand": "Rozwiń menu",
  "nav.collapse": "Zwiń menu",
  "nav.trail": "Ścieżka",
  "nav.systems": "Systemy",
  "nav.objects": "Obiekty",
  "nav.topics": "Tematy",
  "nav.queues": "Kolejki",
  "nav.live": "Na żywo",
  "nav.packages": "Paczki",
  "nav.connector": "Łącznik",
  "nav.import": "Import",
  "nav.settings": "Ustawienia",
  "nav.agent": "Agent AI",
  "nav.section.agent": "Asystent",
  "nav.section.system": "System",
  "nav.section.services": "Usługi",
  "nav.section.brokers": "Tematy i kolejki",
  "nav.section.integrator": "Integrator",
  "common.empty": "Brak pozycji",
  "common.retry": "Spróbuj ponownie",
  "common.prev": "Poprzednia strona",
  "common.next": "Następna strona",
  "common.of": "z",
  "common.save": "Zapisz",
  "common.cancel": "Anuluj",
  "common.delete": "Usuń",
  "common.close": "Zamknij",
  "common.copy": "Kopiuj",
  "common.search": "Szukaj…",
  "common.clear": "Wyczyść",
  "common.noMatches": "Brak wyników",
  "api.failed": "Nie udało się pobrać danych.",
  "api.offline": "Brak połączenia z API. Serwer nie odpowiada (npm run dev).",
  "api.notFound": "Backend nie zna tego adresu",
  "api.restart": "Uruchom ponownie backend: może być w starszej wersji niż UI.",
  "api.error": "Błąd usługi",
  "common.copied": "Skopiowano",
  "settings.theme": "Ciemny motyw",
  "settings.advanced": "Widok zaawansowany",
  "settings.packagesMenu": "Menu Paczki",
  "settings.connectorMenu": "Menu Łącznik",
  "settings.publicHost": "Host publiczny",
  "settings.publicHostHint":
    "Domena lub adres IP, pod którym inne maszyny sięgają do freerest (np. hostname z Cloudflare). Puste: adresy użyją zmiennej FREEREST_PUBLIC_HOST albo nazwy komputera.",
};


const english: Record<string, string> = { ...EN };

function readLang(): Lang {
  try {
    const saved = localStorage.getItem(LANG_KEY);
    return saved === "en" ? "en" : "pl";
  } catch {
    return "pl";
  }
}

let lang: Lang = readLang();
const listeners = new Set<() => void>();

export function getLang(): Lang {
  return lang;
}

export function setLang(next: Lang): void {
  if (next === lang) return;
  lang = next;
  try {
    localStorage.setItem(LANG_KEY, next);
  } catch {
    /* bez localStorage język obowiązuje tylko do odświeżenia */
  }
  if (typeof document !== "undefined") document.documentElement.lang = next;
  listeners.forEach((fn) => fn());
}

/** Bieżący język; komponent przerysowuje się po zmianie w Ustawieniach. */
export function useLang(): Lang {
  return useSyncExternalStore(
    (fn) => {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
    () => lang,
    () => lang,
  );
}

export function t(key: string): string {
  const text = (lang === "en" ? english[key] : undefined) ?? messages[key];
  if (text === undefined) {
    console.error(`Brak tekstu dla klucza: ${key}`);
    return key;
  }
  return text;
}

/** Teksty modułu: polskie (wymagane) i opcjonalnie angielskie (nadpisują `i18n-en.ts`). */
export function registerMessages(map: Record<string, string>, en?: Record<string, string>): void {
  Object.assign(messages, map);
  if (en) Object.assign(english, en);
}

/** Wszystkie klucze polskie (test kompletności tłumaczeń). */
export function messageKeys(): string[] {
  return Object.keys(messages);
}

/** Klucze bez tłumaczenia angielskiego. */
export function missingEnglish(): string[] {
  return Object.keys(messages).filter((k) => english[k] === undefined);
}
