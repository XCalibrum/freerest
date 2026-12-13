/** shell: szyna nawigacyjna (zwijana, na wąskim ekranie szuflada), motyw, tryb zaawansowany. */

import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import { NavLink, useLocation } from "react-router-dom";
import { api, apiMessage } from "../../shared/api";
import { setLang, t, useLang } from "../../shared/i18n";
import { cn } from "../../shared/cn";
import { useMediaQuery } from "../../shared/useMediaQuery";
import { ChipsSelect, Icon, SwitchField, TextField, type IconName } from "../design_system";
import { AboutCard, VersionTag } from "./about";

export type MenuItem = {
  to: string;
  labelKey: string;
  icon: IconName;
  /** Pozycja, którą widać dopiero po włączeniu w Ustawieniach. */
  optional?: boolean;
};

export type MenuSection = {
  /** Klucz tekstu tytułu sekcji (i18n). */
  titleKey: string;
  items: MenuItem[];
};

/** Menu w sekcjach: Usługi, Brokerzy, Integrator, Asystent, System (Ustawienia, Na żywo, Paczki na końcu).
 * Pozycje opcjonalne (`Paczki`, `Łącznik`) są domyślnie ukryte (przełączniki w Ustawieniach). */
export const NAV_SECTIONS: MenuSection[] = [
  {
    titleKey: "nav.section.services",
    items: [
      { to: "/systemy", labelKey: "nav.systems", icon: "systems" },
      { to: "/obiekty", labelKey: "nav.objects", icon: "objects" },
      { to: "/import", labelKey: "nav.import", icon: "import" },
    ],
  },
  {
    titleKey: "nav.section.brokers",
    items: [
      { to: "/kolejki", labelKey: "nav.queues", icon: "queues" },
      { to: "/tematy", labelKey: "nav.topics", icon: "events" },
    ],
  },
  {
    titleKey: "nav.section.integrator",
    items: [{ to: "/lacznik", labelKey: "nav.connector", icon: "connector", optional: true }],
  },
  {
    titleKey: "nav.section.agent",
    items: [{ to: "/agent", labelKey: "nav.agent", icon: "agent" }],
  },
  {
    titleKey: "nav.section.system",
    items: [
      { to: "/ustawienia", labelKey: "nav.settings", icon: "settings" },
      { to: "/na-zywo", labelKey: "nav.live", icon: "live" },
      { to: "/paczki", labelKey: "nav.packages", icon: "packages", optional: true },
    ],
  },
];

/** Płaska lista pozycji (spójne z poprzednim kontraktem `NAV_ITEMS`). */
export const NAV_ITEMS: MenuItem[] = NAV_SECTIONS.flatMap((s) => s.items);

/** Znak aplikacji: nowe logo FreeRest (klamry REST z węzłem). Dekoracyjny, nazwę podaje napis obok. */
export function LogoMark({ size = 26 }: { size?: number }) {
  return (
    <img
      src="/brand/freerest-app-icon.svg"
      width={size}
      height={size}
      alt=""
      aria-hidden="true"
      className="shrink-0 select-none"
      draggable={false}
    />
  );
}

/** Od tej szerokości szyna stoi obok treści, poniżej jest szufladą otwieraną znakiem menu. */
const WIDE_QUERY = "(min-width: 768px)";
const NAV_ID = "app-nav";
const COLLAPSE_KEY = "freerest.rail.collapsed";
/** Opcjonalne pozycje są domyślnie ukryte, widoczne dopiero po włączeniu w Ustawieniach.
 * Klucz mapy to adres pozycji, wartość to klucz stanu w `localStorage`. */
const OPTIONAL_STORAGE: Record<string, string> = {
  "/paczki": "freerest.nav.packages",
  "/lacznik": "freerest.nav.connector",
};

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === "1";
  } catch {
    return false;
  }
}

/** Widoczność opcjonalnych pozycji menu z `localStorage`, bez niego wszystkie ukryte. */
function readOptionalState(): Record<string, boolean> {
  try {
    return Object.fromEntries(
      Object.entries(OPTIONAL_STORAGE).map(([to, key]) => [to, localStorage.getItem(key) === "1"]),
    );
  } catch {
    return Object.fromEntries(Object.keys(OPTIONAL_STORAGE).map((to) => [to, false]));
  }
}

const SettingsContext = createContext<{
  advanced: boolean;
  setAdvanced: (v: boolean) => void;
  dark: boolean;
  setDark: (v: boolean) => void;
  /** Widoczność opcjonalnych pozycji menu: adres pozycji (`to`) → włączona w Ustawieniach. */
  showOptional: Record<string, boolean>;
  setShowOptional: (to: string, v: boolean) => void;
}>({
  advanced: false,
  setAdvanced: () => {},
  dark: false,
  setDark: () => {},
  showOptional: {},
  setShowOptional: () => {},
});

export function AdvancedOnly(props: { children: ReactNode }) {
  const { advanced } = useContext(SettingsContext);
  return advanced ? <>{props.children}</> : null;
}

export function useAdvancedView() {
  return useContext(SettingsContext);
}

export function AppShell(props: { children: ReactNode }) {
  // zmiana języka przerysowuje szynę i od nowa montuje bieżący ekran (teksty brane są przy renderze)
  const lang = useLang();
  const [advanced, setAdvancedState] = useState(
    () => localStorage.getItem("freerest.advanced") === "1",
  );
  const [dark, setDark] = useState(() => localStorage.getItem("freerest.dark") === "1");
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [showOptional, setShowOptionalState] = useState<Record<string, boolean>>(readOptionalState);
  const [drawer, setDrawer] = useState(false);
  const wide = useMediaQuery(WIDE_QUERY);
  const navRef = useRef<HTMLElement>(null);
  const burgerRef = useRef<HTMLButtonElement>(null);
  const { pathname } = useLocation();

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("freerest.dark", dark ? "1" : "0");
  }, [dark]);

  // wybór pozycji i powrót do układu szerokiego zamykają szufladę
  useEffect(() => setDrawer(false), [pathname, wide]);
  // po otwarciu szuflady fokus wchodzi w menu
  useEffect(() => {
    if (drawer) navRef.current?.querySelector<HTMLElement>("a, button")?.focus();
  }, [drawer]);

  const setAdvanced = (v: boolean) => {
    setAdvancedState(v);
    localStorage.setItem("freerest.advanced", v ? "1" : "0");
  };
  const setShowOptional = (to: string, v: boolean) => {
    setShowOptionalState((m) => ({ ...m, [to]: v }));
    const key = OPTIONAL_STORAGE[to];
    if (key) localStorage.setItem(key, v ? "1" : "0");
  };
  const closeDrawer = () => {
    setDrawer(false);
    burgerRef.current?.focus();
  };

  /** Escape zamyka szufladę, a Tab krąży wewnątrz menu dopóki jest otwarta. */
  const onDrawerKey = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      closeDrawer();
      return;
    }
    if (e.key !== "Tab") return;
    const items = Array.from(
      navRef.current?.querySelectorAll<HTMLElement>("a[href], button:not([disabled])") ?? [],
    );
    const first = items[0];
    const last = items[items.length - 1];
    if (!first || !last) return;
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  };

  const toggleCollapsed = () => {
    setCollapsed((c) => {
      try {
        localStorage.setItem(COLLAPSE_KEY, c ? "0" : "1");
      } catch {
        /* stan szyny tylko na tę sesję */
      }
      return !c;
    });
  };

  /** Sekcje widoczne w szynie: pozycje opcjonalne (Paczki, Łącznik) dopiero po włączeniu w Ustawieniach. */
  const sections = NAV_SECTIONS.map((section) => ({
    ...section,
    items: section.items.filter((item) => !item.optional || showOptional[item.to]),
  })).filter((section) => section.items.length > 0);
  /** Zwinięta szyna na szerokim ekranie: same ikony, tytuły sekcji zastępuje linia. */
  const iconsOnly = wide && collapsed;

  return (
    <SettingsContext.Provider
      value={{ advanced, setAdvanced, dark, setDark, showOptional, setShowOptional }}
    >
      <div className="flex h-full">
        {(wide || drawer) && (
          <>
            <nav
              id={NAV_ID}
              ref={navRef}
              aria-label={t("nav.menu")}
              onKeyDown={wide ? undefined : onDrawerKey}
              className={cn(
                "flex flex-col border-r border-line bg-surface",
                wide
                  ? cn("relative shrink-0 transition-[width]", collapsed ? "w-14" : "w-56")
                  : "fixed bottom-0 left-0 top-0 z-40 w-64 max-w-[85vw] overflow-y-auto shadow-xl",
              )}
            >
              <div
                className={cn(
                  "flex h-14 shrink-0 items-center gap-2 border-b border-line px-3",
                  wide && collapsed && "justify-center px-0",
                )}
              >
                <LogoMark />
                <span
                  className={cn(
                    "text-sm font-semibold tracking-widest text-ink",
                    wide && collapsed && "sr-only",
                  )}
                >
                  {t("app.logo")}
                </span>
              </div>
              <ul className="flex-1 space-y-1 p-1.5">
                {sections.map((section, i) => (
                  <li key={section.titleKey} className="space-y-1">
                    {iconsOnly ? (
                      i > 0 && <hr className="mx-2 my-1 border-t border-line" />
                    ) : (
                      <span className="block px-2.5 pt-1.5 text-xs font-semibold uppercase tracking-wider text-muted">
                        {t(section.titleKey)}
                      </span>
                    )}
                    <ul className="space-y-0.5">
                      {section.items.map((item) => (
                        <li key={item.to}>
                          <NavLink
                            to={item.to}
                            title={iconsOnly ? t(item.labelKey) : undefined}
                            className={({ isActive }) =>
                              cn(
                                "flex items-center gap-3 rounded-lg px-2.5 py-2 text-sm transition-colors",
                                isActive
                                  ? "bg-raised text-ink shadow-glow"
                                  : "text-muted hover:bg-raised hover:text-ink",
                              )
                            }
                          >
                            <Icon name={item.icon} className="h-5 w-5 shrink-0" />
                            <span className={cn(iconsOnly && "sr-only")}>{t(item.labelKey)}</span>
                          </NavLink>
                        </li>
                      ))}
                    </ul>
                  </li>
                ))}
              </ul>
              {wide ? (
                <button
                  type="button"
                  onClick={toggleCollapsed}
                  aria-label={collapsed ? t("nav.expand") : t("nav.collapse")}
                  aria-expanded={!collapsed}
                  className="m-1.5 flex items-center justify-center rounded-lg p-2 text-muted transition-colors hover:bg-raised hover:text-ink"
                >
                  <Icon name={collapsed ? "expand" : "collapse"} className="h-4 w-4" />
                </button>
              ) : (
                <button
                  type="button"
                  onClick={closeDrawer}
                  className="m-1.5 flex items-center justify-center gap-2 rounded-lg p-2 text-sm text-muted transition-colors hover:bg-raised hover:text-ink"
                >
                  <Icon name="close" className="h-4 w-4" /> {t("nav.close")}
                </button>
              )}
              <VersionTag compact={iconsOnly} />
            </nav>
            {!wide && (
              <div
                className="fixed inset-0 z-30 bg-black/50"
                aria-hidden
                onClick={() => closeDrawer()}
              />
            )}
          </>
        )}
        {!wide && (
          <button
            ref={burgerRef}
            type="button"
            aria-label={t("nav.open")}
            aria-expanded={drawer}
            aria-controls={NAV_ID}
            onClick={() => setDrawer(true)}
            className="fixed left-2 top-2 z-30 rounded-lg border border-line bg-surface p-2 text-muted shadow-card transition-colors hover:text-ink"
          >
            <Icon name="menu" className="h-5 w-5" />
          </button>
        )}
        <main key={lang} className="min-w-0 flex-1 overflow-y-auto pt-12 md:pt-0">
          {props.children}
        </main>
      </div>
    </SettingsContext.Provider>
  );
}

/** `extra` — karty modułów biznesowych (np. brokery) wstawiane przez `App`; shell ich nie zna. */
export function SettingsPage(props: { extra?: ReactNode } = {}) {
  const { advanced, setAdvanced, dark, setDark, showOptional, setShowOptional } =
    useContext(SettingsContext);
  const lang = useLang();
  const LANG_LABEL = { pl: "Polski", en: "English" } as const;
  const [publicHost, setPublicHost] = useState<string | null>(null);
  const [hostError, setHostError] = useState("");
  // Host publiczny żyje w bazie na backendzie: ładuj przy montowaniu, zapisuj po wyjściu z pola.
  useEffect(() => {
    void api<{ public_host?: string } | null>("/api/settings")
      .then((d) => setPublicHost(d?.public_host ?? ""))
      .catch(() => {});
  }, []);
  const saveHost = async (value: string) => {
    try {
      const d = await api<{ public_host?: string } | null>("/api/settings", {
        method: "PUT",
        json: { public_host: value },
      });
      setPublicHost(d?.public_host ?? "");
      setHostError("");
    } catch (e) {
      setHostError(apiMessage(e));
    }
  };
  return (
    <div className="w-full px-4 py-6 animate-fade-in sm:px-8 sm:py-8">
      <h1 className="mb-4 text-lg font-semibold tracking-tight">{t("nav.settings")}</h1>
      <div className="rounded-xl border border-line bg-surface p-2 shadow-card">
        <div className="px-1 py-1.5">
          <ChipsSelect
            label={t("settings.language")}
            options={[LANG_LABEL.pl, LANG_LABEL.en]}
            value={LANG_LABEL[lang]}
            onSelect={(v) => setLang(v === LANG_LABEL.en ? "en" : "pl")}
          />
        </div>
        <SwitchField label={t("settings.advanced")} checked={advanced} onChange={setAdvanced} />
        <SwitchField label={t("settings.theme")} checked={dark} onChange={setDark} />
        <SwitchField
          label={t("settings.packagesMenu")}
          checked={showOptional["/paczki"]}
          onChange={(v) => setShowOptional("/paczki", v)}
        />
        <SwitchField
          label={t("settings.connectorMenu")}
          checked={showOptional["/lacznik"]}
          onChange={(v) => setShowOptional("/lacznik", v)}
        />
        <div className="px-1 py-1.5">
          <TextField
            label={t("settings.publicHost")}
            value={publicHost ?? ""}
            hint={t("settings.publicHostHint")}
            onCommit={(v) => void saveHost(v)}
          />
          {hostError && <p className="mt-1 text-xs text-danger">{hostError}</p>}
        </div>
      </div>
      {props.extra && <div className="mt-4">{props.extra}</div>}
      <AboutCard />
    </div>
  );
}
