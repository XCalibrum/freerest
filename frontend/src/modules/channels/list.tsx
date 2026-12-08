/** Lista wszystkich tematów albo kolejek (menu Tematy i Kolejki): także kanały bez systemu
 * i założone klientem prosto na brokerze. Bez nagłówka strony — menu pokazuje bieżącą pozycję
 * (jak Systemy/Obiekty/Paczki). Filtr tekstem i systemem — ukryty, dopóki nie ma czego filtrować
 * (ładowanie, pusta lista). */

import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, apiMessage } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import {
  Badge,
  ChipsSelect,
  EmptyState,
  ErrorNote,
  Field,
  Page,
  TRow,
  Table,
  type IconName,
} from "../design_system";
import { StateBadge } from "./index";

registerMessages({
  "chl.search": "Szukaj po nazwie lub kluczu",
  "chl.system": "System",
  "chl.all": "wszystkie",
  "chl.none": "bez systemu",
  "chl.name": "Nazwa",
  "chl.state": "Stan",
  "chl.dlq": "DLQ",
  "chl.noHits": "Nic nie pasuje do wyszukiwania.",
});

export type ChannelRow = {
  slug: string;
  name: string;
  system: string;
  dead_letter_of?: string;
  config?: { state: string };
};

/** Filtr listy: tekst w kluczu lub nazwie, system („wszystkie”, „bez systemu” albo klucz systemu). */
export function matchesChannel(row: ChannelRow, q: string, system: string): boolean {
  const needle = q.trim().toLowerCase();
  if (needle && !`${row.slug} ${row.name}`.toLowerCase().includes(needle)) return false;
  if (system === t("chl.all")) return true;
  if (system === t("chl.none")) return !row.system;
  return row.system === system;
}

export function ChannelListPage(props: {
  /** `/api/topics` albo `/api/queues`. */
  endpoint: string;
  /** Adres ekranu kanału, np. `/tematy`. */
  base: string;
  icon: IconName;
}) {
  const navigate = useNavigate();
  const [rows, setRows] = useState<ChannelRow[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [q, setQ] = useState("");
  const [system, setSystem] = useState(t("chl.all"));
  const [error, setError] = useState("");
  const load = () => {
    void api<ChannelRow[]>(props.endpoint)
      .then((list) => {
        setRows(Array.isArray(list) ? list : []);
        setError("");
        setLoaded(true);
      })
      .catch((e) => {
        setError(apiMessage(e));
        setLoaded(true);
      });
  };
  useEffect(load, [props.endpoint]);
  const systems = [...new Set(rows.map((r) => r.system).filter(Boolean))].sort();
  const options = [t("chl.all"), ...(rows.some((r) => !r.system) ? [t("chl.none")] : []), ...systems];
  const shown = rows
    .filter((r) => matchesChannel(r, q, system))
    .sort((a, b) => a.slug.localeCompare(b.slug));
  return (
    <Page>
      {error && <ErrorNote label={error} onRetry={load} />}
      {/* do załadowania i przy pustej liście nic nie ma do filtrowania — menu i tak mówi, gdzie jesteśmy */}
      {loaded && rows.length > 0 && (
        <div className="mb-4 flex flex-wrap items-end gap-4">
          <div className="w-full max-w-md">
            <Field label={t("chl.search")} value={q} onChange={setQ} />
          </div>
          {options.length > 2 && (
            <ChipsSelect label={t("chl.system")} options={options} value={system} onSelect={setSystem} />
          )}
        </div>
      )}
      {loaded && !error && (
        shown.length === 0 ? (
          <EmptyState label={rows.length === 0 ? t("common.empty") : t("chl.noHits")} icon={props.icon} />
        ) : (
          <Table framed head={[t("chl.name"), t("chl.system"), t("chl.state")]}>
            {shown.map((r) => (
              <TRow
                key={r.slug}
                onClick={() => navigate(`${props.base}/${encodeURIComponent(r.slug)}`)}
                cells={[
                  <div key="n" className="min-w-0">
                    <div className="truncate font-medium">{r.name || r.slug}</div>
                    {r.name && r.name !== r.slug && (
                      <div className="truncate font-mono text-xs text-muted">{r.slug}</div>
                    )}
                  </div>,
                  <span key="s" className="whitespace-nowrap text-muted">
                    {r.system || t("chl.none")}
                  </span>,
                  <span key="st" className="flex gap-1 whitespace-nowrap">
                    {r.dead_letter_of && <Badge>{t("chl.dlq")}</Badge>}
                    {r.config && <StateBadge state={r.config.state} />}
                  </span>,
                ]}
              />
            ))}
          </Table>
        )
      )}
    </Page>
  );
}
