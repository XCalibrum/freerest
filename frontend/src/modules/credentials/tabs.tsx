/** Przełącznik sekcji zakładki Łącznik: Łączniki i Poświadczenia (dwie zakładki w nagłówku). */

import { NavLink } from "react-router-dom";
import { t } from "../../shared/i18n";
import "./messages";

const TABS = [
  { to: "/lacznik", labelKey: "lacz.tab.connectors", end: true },
  { to: "/lacznik/poswiadczenia", labelKey: "lacz.tab.credentials", end: false },
];

export function ConnectorTabs() {
  return (
    <nav aria-label={t("lacz.tabs")} className="mb-4 flex gap-1 border-b border-line">
      {TABS.map((tab) => (
        <NavLink
          key={tab.to}
          to={tab.to}
          end={tab.end}
          className={({ isActive }) =>
            `-mb-px border-b-2 px-3 py-2 text-sm transition-colors ${
              isActive ? "border-accent font-medium text-ink" : "border-transparent text-muted hover:text-ink"
            }`
          }
        >
          {t(tab.labelKey)}
        </NavLink>
      ))}
    </nav>
  );
}
