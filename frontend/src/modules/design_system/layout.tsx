/** Układ ekranów: nagłówki, karty, kafelki, listy, modale. */

import { ReactNode, useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { t } from "../../shared/i18n";
import { Badge, Button, Icon, IconButton, Pencil, type IconName, type TintColor } from "./controls";

/** Ekran: treść na całą dostępną szerokość (bez limitu szerokości), nagłówek z tytułem i akcjami u góry
 * (tylko gdy ma treść — strony samej sekcji z menu nie powtarzają nazwy, menu już ją pokazuje). */
export function Page(props: {
  title?: string;
  subtitle?: string;
  actions?: ReactNode;
  crumbs?: Crumb[];
  children: ReactNode;
}) {
  const hasHeader = Boolean(props.crumbs || props.title || props.subtitle || props.actions);
  return (
    <div className="w-full px-4 py-6 animate-fade-in sm:px-8 sm:py-8">
      {hasHeader && (
        <header className="mb-6 flex flex-wrap items-end gap-3">
          <div className="min-w-0 flex-1">
            {props.crumbs && (
              <div className="mb-1.5">
                <Crumbs items={props.crumbs} />
              </div>
            )}
            {props.title && (
              <h1 className="truncate text-lg font-semibold tracking-tight">{props.title}</h1>
            )}
            {props.subtitle && <p className="mt-0.5 text-sm text-muted">{props.subtitle}</p>}
          </div>
          {props.actions && <div className="flex flex-wrap items-center gap-2">{props.actions}</div>}
        </header>
      )}
      {props.children}
    </div>
  );
}


/** Jeden poziom ścieżki: etykieta i adres, pusty adres = bieżący ekran. */
export type Crumb = { label: string; to?: string };

/** Ścieżka dostępu do bieżącego ekranu, np. Systemy / Kamienica / Usługi / domofon. */
export function Crumbs(props: { items: Crumb[] }) {
  return (
    <nav aria-label={t("nav.trail")} className="flex flex-wrap items-center gap-1">
      {props.items.map((item, index) => (
        <span className="flex items-center gap-1" key={`${item.label}-${String(index)}`}>
          {index > 0 && <Icon name="chevron" className="h-3.5 w-3.5 shrink-0 text-muted" />}
          {item.to ? (
            <Link
              to={item.to}
              className="rounded text-xs text-muted transition-colors hover:text-ink"
            >
              {item.label}
            </Link>
          ) : (
            <span aria-current="page" className="truncate text-xs font-medium">
              {item.label}
            </span>
          )}
        </span>
      ))}
    </nav>
  );
}

/** Stan otwarcia sekcji przeżywa zamknięcie karty: ciasteczko na pół roku, ważne dla całej strony. */
const OPEN_COOKIE = "freerest.open.";
const OPEN_MAX_AGE = 180 * 24 * 60 * 60;

function readCookie(name: string): string | null {
  for (const pair of document.cookie.split(";")) {
    const [raw = "", ...value] = pair.trim().split("=");
    if (raw === name) return value.join("=");
  }
  return null;
}

export function readOpen(key: string | undefined, fallback: boolean): boolean {
  if (!key) return fallback;
  const saved = readCookie(`${OPEN_COOKIE}${key}`);
  return saved === null ? fallback : saved === "1";
}

export function saveOpen(key: string | undefined, open: boolean) {
  if (!key) return;
  try {
    document.cookie = `${OPEN_COOKIE}${key}=${open ? "1" : "0"}; path=/; max-age=${String(OPEN_MAX_AGE)}; SameSite=Lax`;
  } catch {
    // bez dostępu do ciasteczek: stan otwarcia tylko na czas wizyty
  }
}

/** Odcień nagłówka sekcji: tło plus lewy pasek — tytuł wyraźnie oddzielony od treści. */
const HEADER_TONE: Record<TintColor, string> = {
  blue: "border-l-accent bg-fill-blue",
  green: "border-l-tint-green bg-fill-green",
  amber: "border-l-tint-amber bg-fill-amber",
  violet: "border-l-tint-violet bg-fill-violet",
  rose: "border-l-tint-rose bg-fill-rose",
};

/** Karta z nagłówkiem. `collapsible` robi z tytułu przycisk zwijający treść (`aria-expanded`);
 * `storageKey` zapamiętuje stan otwarcia w ciasteczku. `count` to licznik obok tytułu.
 * `info` to miejsce pod iconkę (i) z wyjaśnieniem parametrów (np. `InfoTooltip`). */
export function Card(props: {
  title?: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  noPadding?: boolean;
  id?: string;
  count?: number;
  tone?: TintColor;
  collapsible?: boolean;
  defaultOpen?: boolean;
  storageKey?: string;
  info?: ReactNode;
  /** powiadomienie o zmianie stanu zwinięcia (dla modułu, który np. podtrzymuje linie łączenia) */
  onToggle?: (open: boolean) => void;
}) {
  const [open, setOpen] = useState(() =>
    props.collapsible ? readOpen(props.storageKey, props.defaultOpen ?? true) : true,
  );
  const bodyId = useId();
  const toggle = () => {
    saveOpen(props.storageKey, !open);
    setOpen(!open);
    props.onToggle?.(!open);
  };
  const heading = (
    <>
      <span className="truncate">{props.title}</span>
      {props.count !== undefined && <Badge tone={props.tone}>{String(props.count)}</Badge>}
    </>
  );
  const toneClass = props.tone ? HEADER_TONE[props.tone] : "bg-raised";
  return (
    <section
      id={props.id}
      className={`scroll-mt-4 overflow-hidden rounded-xl border border-line bg-surface shadow-card ${props.className ?? ""}`}
    >
      {(props.title || props.actions) && (
        <header
          className={`flex items-center gap-2 border-l-4 px-4 py-3 ${open ? "border-b border-line" : ""} ${toneClass}`}
        >
          <div className="min-w-0 flex-1">
            {props.collapsible ? (
              <h2 className="text-base font-semibold">
                <button
                  type="button"
                  aria-expanded={open}
                  aria-controls={bodyId}
                  onClick={toggle}
                  className="-ml-1 flex max-w-full items-center gap-1.5 rounded px-1 py-0.5 text-left transition-colors hover:bg-raised"
                >
                  <Icon
                    name="chevron"
                    className={`h-3.5 w-3.5 shrink-0 text-muted transition-transform ${open ? "rotate-90" : ""}`}
                  />
                  {heading}
                </button>
              </h2>
            ) : (
              <h2 className="flex items-center gap-1.5 text-base font-semibold">{heading}</h2>
            )}
            {props.subtitle && <p className="text-xs text-muted">{props.subtitle}</p>}
          </div>
          {props.info && <div className="flex shrink-0 items-center">{props.info}</div>}
          {props.actions && (
            <div className="flex shrink-0 items-center gap-1">{props.actions}</div>
          )}
        </header>
      )}
      <div id={bodyId} hidden={!open} className={props.noPadding ? "" : "p-4"}>
        {props.children}
      </div>
    </section>
  );
}

export function TileGrid(props: { children: ReactNode }) {
  return <ul className="grid grid-cols-1 items-stretch gap-3 sm:grid-cols-2 xl:grid-cols-3">{props.children}</ul>;
}

export function EmptyState(props: { label: string; icon?: IconName }) {
  return (
    <div className="flex h-full min-h-40 flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-line px-6 py-14 text-center">
      <Icon name={props.icon ?? "inbox"} className="h-7 w-7 text-muted" />
      <p className="text-sm text-muted">{props.label}</p>
    </div>
  );
}

/** Co nie wyszło przy pobieraniu danych: pokazuje komunikat serwera zamiast pustego ekranu. */
export function ErrorNote(props: { label: string; onRetry?: () => void; action?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-danger/40 bg-danger/10 px-4 py-3 text-sm">
      <p className="min-w-0 flex-1 text-ink">{props.label}</p>
      <span className="flex shrink-0 items-center gap-2">
        {props.onRetry && (
          <Button variant="secondary" icon="settings" onClick={props.onRetry}>
            {t("common.retry")}
          </Button>
        )}
        {props.action}
      </span>
    </div>
  );
}

/** Lista wierszy (endpointy, rekordy, komunikaty). */
export function RowList(props: { children: ReactNode }) {
  return <ul className="divide-y divide-line text-sm">{props.children}</ul>;
}

/** Stronicowanie listy: zakres „1–50 z 230” i strzałki. Nic nie rysuje, gdy wszystko mieści się na jednej stronie. */
export function Pager(props: { page: number; pageSize: number; total: number; onPage: (page: number) => void }) {
  const { page, pageSize, total } = props;
  if (total <= pageSize) return null;
  const last = Math.max(0, Math.ceil(total / pageSize) - 1);
  const from = page * pageSize + 1;
  const to = Math.min(total, (page + 1) * pageSize);
  return (
    <nav className="flex items-center justify-end gap-2 border-t border-line px-4 py-2 text-xs text-muted">
      <span>
        {from}–{to} {t("common.of")} {total}
      </span>
      <IconButton
        icon="chevron"
        label={t("common.prev")}
        className="rotate-180"
        disabled={page <= 0}
        onClick={() => props.onPage(page - 1)}
      />
      <IconButton
        icon="chevron"
        label={t("common.next")}
        disabled={page >= last}
        onClick={() => props.onPage(page + 1)}
      />
    </nav>
  );
}

/** Wiersz: klikalna treść obok kolumny akcji (bez zagnieżdżonych buttonów, jak Tile).
 * `to` zmienia treść w hiperlink do szczegółów/edycji elementu: nazwa z ołówkiem. */
export function Row(props: {
  title: ReactNode;
  subtitle?: string;
  badge?: string;
  actions?: ReactNode;
  onClick?: () => void;
  to?: string;
}) {
  const body = (
    <div className="min-w-0 flex-1">
      <div className="flex items-center gap-2">
        <span className="truncate font-medium">{props.title}</span>
        {props.to && <Pencil />}
        {props.badge && <Badge>{props.badge}</Badge>}
      </div>
      {props.subtitle && <div className="mt-0.5 text-xs text-muted">{props.subtitle}</div>}
    </div>
  );
  const clickable = props.to ? (
    <Link to={props.to} className="flex min-w-0 flex-1 items-center gap-2 text-left">
      {body}
    </Link>
  ) : props.onClick ? (
    <button
      type="button"
      className="flex min-w-0 flex-1 items-center gap-2 text-left"
      onClick={props.onClick}
    >
      {body}
    </button>
  ) : (
    body
  );
  return (
    <li className="flex items-center gap-2 px-4 py-2.5">
      {clickable}
      {props.actions && <div className="flex shrink-0 items-center gap-1">{props.actions}</div>}
    </li>
  );
}

/** Tabela z nagłówkiem kolumn (np. pola obiektu): etykieta kolumny raz na górze, a nie w każdym wierszu.
 * `framed` — samodzielna tabela prosto na tle strony (bez `Card`): ramka, cień i tło jak karta,
 * i zacieniony nagłówek, żeby nie zlewała się z tłem. */
export function Table(props: { head: (string | null)[]; children: ReactNode; framed?: boolean }) {
  return (
    <div
      className={`w-full overflow-x-auto ${props.framed ? "rounded-xl border border-line bg-surface shadow-card" : ""}`}
    >
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr className={`border-b border-line ${props.framed ? "bg-raised" : ""}`}>
            {props.head.map((h, i) => (
              <th
                key={i}
                scope="col"
                className="px-4 py-2 text-left text-xs font-medium uppercase tracking-wide text-muted first:w-full first:pr-4"
              >
                {h ?? ""}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">{props.children}</tbody>
      </table>
    </div>
  );
}

/** Wiersz tabeli: komórki 1:1 z nagłówkiem kolumn, pierwsza komórka rozciąga się.
 * Akcje w wierszu (przyciski, przełączniki) zatrzymują `stopPropagation`, żeby klik nie otworzył wiersza. */
export function TRow(props: { cells: ReactNode[]; onClick?: () => void }) {
  return (
    <tr
      onClick={props.onClick}
      className={props.onClick ? "cursor-pointer transition-colors hover:bg-raised/50" : ""}
    >
      {props.cells.map((cell, i) => (
        <td key={i} className="px-4 py-2.5 align-middle first:w-full first:pr-4">
          {cell}
        </td>
      ))}
    </tr>
  );
}

const dialogClass =
  "fixed inset-0 z-50 m-auto h-fit max-h-[88vh] overflow-auto rounded-xl border border-line bg-surface text-ink shadow-glow backdrop:bg-black/50";

function openDialog(dialog: HTMLDialogElement | null) {
  if (!dialog) return;
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

/** Okno z formularzem: „Anuluj” zamyka, zapis wysyła. `wide` to szersze okno na dłuższe formularze,
 * `large` — prawie cały ekran (drzewa, podglądy obok siebie). */
export function Modal(props: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  onSubmit?: () => void;
  submitLabel?: string;
  wide?: boolean;
  large?: boolean;
}) {
  const width = props.large
    ? "w-[min(96vw,80rem)]"
    : props.wide
      ? "w-[min(92vw,44rem)]"
      : "w-[min(92vw,34rem)]";
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    openDialog(ref.current);
  }, []);
  const close = () => {
    if (ref.current && typeof ref.current.close === "function") ref.current.close();
    props.onClose();
  };
  return (
    <dialog
      ref={ref}
      onClose={close}
      onClick={(e) => e.target === e.currentTarget && close()}
      className={`${dialogClass} animate-fade-in ${width}`}
    >
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          if (props.onSubmit) props.onSubmit();
        }}
      >
        <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
          <h2 className="text-sm font-semibold">{props.title}</h2>
          <IconButton label={t("common.close")} icon="close" onClick={close} />
        </header>
        <div className="grid gap-3 p-4">{props.children}</div>
        <footer className="flex justify-end gap-2 border-t border-line px-4 py-3">
          <Button variant="ghost" onClick={close}>
            {t("common.cancel")}
          </Button>
          {props.onSubmit && <Button variant="primary" type="submit">{props.submitLabel ?? t("common.save")}</Button>}
        </footer>
      </form>
    </dialog>
  );
}

/** Potwierdzenie operacji nieodwracalnej. */
export function ConfirmDialog(props: {
  title: string;
  message?: string;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    openDialog(ref.current);
  }, []);
  return (
    <dialog ref={ref} onClose={props.onCancel} className={`${dialogClass} w-[min(92vw,24rem)]`}>
      <div className="p-4">
        <h2 className="text-sm font-semibold">{props.title}</h2>
        {props.message && <p className="mt-1 text-sm text-muted">{props.message}</p>}
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={props.onCancel}>
            {t("common.cancel")}
          </Button>
          <Button variant="danger" onClick={props.onConfirm}>
            {t("common.delete")}
          </Button>
        </div>
      </div>
    </dialog>
  );
}

export { TILE_FILL, Tile } from "./tile";
