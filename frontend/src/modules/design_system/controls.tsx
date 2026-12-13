/** Kontrolki formularzy i akcji. Bez logiki biznesowej i bez wywołań API. */

import { KeyboardEvent, ReactNode, useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { t } from "../../shared/i18n";

/** Ikony aplikacji: siatka 24×24, kreska bieżącym kolorem tekstu. */
const PATHS = {
  systems: "M12 3 3 7.5 12 12l9-4.5L12 3Z M3 16.5 12 21l9-4.5 M3 12 12 16.5 21 12",
  objects:
    "M12 3c-4.4 0-8 1.3-8 3v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6c0-1.7-3.6-3-8-3Z M4 9c0 1.7 3.6 3 8 3s8-1.3 8-3",
  events: "M13 2 4.5 13.5H11l-1 8.5 9.5-12H13.5l-.5-8Z",
  live: "M3 12h4l2.5-6.5 5 13 2.5-6.5h4",
  queues:
    "M3 13h4.5l1.5 3h6l1.5-3H21 M3 13V8.5L5.5 4h13L21 8.5V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-5Z",
  packages: "M21 8.5 12 3.5 3 8.5v7L12 20.5l9-5v-7Z M3 8.5 12 13.5l9-5 M12 13.5v7",
  import: "M12 16V4.5 M8 8.5 12 4.5l4 4 M4.5 19.5h15",
  settings:
    "M5 6h14 M5 12h14 M5 18h14 M9 6a2 2 0 1 0 4 0a2 2 0 1 0-4 0 M14 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0 M7 18a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
  plus: "M12 5.5v13 M5.5 12h13",
  close: "M6 6l12 12 M18 6 6 18",
  trash: "M4.5 7h15 M9.5 4.5h5 M6.5 7l1 13h9l1-13 M10 10.5v6 M14 10.5v6",
  copy: "M9 9h9.5v11H9z M14.5 9V4.5H5v11H9",
  menu: "M4 6.5h16 M4 12h16 M4 17.5h16",
  collapse: "M11 6l-5 6 5 6 M18 6l-5 6 5 6",
  chevron: "m9 6 6 6-6 6",
  expand: "M6 6l5 6-5 6 M13 6l5 6-5 6",
  sliders:
    "M4 8h6 M16 8h4 M4 16h4 M12 16h8 M12 5.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5 M8 13.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5",
  pencil: "M4 20h4l11-11-4-4L4 16v4Z M13.5 6.5l4 4",
  check: "M4.5 12.5l5 5L19.5 7",
  sun: "M12 7.5a4.5 4.5 0 1 0 4.5 4.5A4.5 4.5 0 0 0 12 7.5Z M12 2.5v2 M12 19.5v2 M2.5 12h2 M19.5 12h2 M5.2 5.2l1.4 1.4 M17.4 17.4l1.4 1.4 M18.8 5.2l-1.4 1.4 M6.6 17.4l-1.4 1.4",
  moon: "M20.5 13.3A8.5 8.5 0 1 1 10.7 3.5a7 7 0 0 0 9.8 9.8Z",
  inbox: "M4 13h4.5l1.5 3h4l1.5-3H20 M4 13V9l2-5h12l2 5v7a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2Z",
  send: "M4.5 12 20 4.5 15.5 20l-4-6-7-2Z",
  lock: "M7.5 11V8a4.5 4.5 0 0 1 9 0v3 M5.5 11h13v9.5h-13z",
  download: "M12 4.5V16 M8 12l4 4 4-4 M4.5 19.5h15",
  search: "M10.5 4a6.5 6.5 0 1 0 0 13a6.5 6.5 0 1 0 0-13 M15.5 15.5 20 20",
  info: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Z M12 7.5v.5 M12 11.5v4.5",
  connector: "M2.5 12a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M16.5 12a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M7.5 12h9",
  folder: "M3.5 6.5A2 2 0 0 1 5.5 4.5h3.2l1.8 2.2h8a2 2 0 0 1 2 2v8.8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2V6.5Z",
  agent:
    "M11 4.5c.8 4.4 3.1 6.7 7.5 7.5-4.4.8-6.7 3.1-7.5 7.5-.8-4.4-3.1-6.7-7.5-7.5 4.4-.8 6.7-3.1 7.5-7.5Z M19 3v4 M17 5h4",
  chat: "M4.5 5h15v11.5H10L5.5 20v-3.5h-1Z M8.5 9h7 M8.5 12.5h4.5",
  attach: "M19 11.5l-6.8 6.8a4.2 4.2 0 0 1-6-6l7-7a2.8 2.8 0 0 1 4 4l-7 7a1.4 1.4 0 0 1-2-2l6.3-6.3",
  stop: "M7 7h10v10H7z",
  file: "M6.5 3.5h7l4 4v13h-11z M13.5 3.5v4h4",
} as const;

export type IconName = keyof typeof PATHS;

export function Icon(props: { name: IconName; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.7}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      className={props.className ?? "h-5 w-5 shrink-0"}
    >
      <path d={PATHS[props.name]} />
    </svg>
  );
}

/** Odcienie rozróżniające foldery i kanały (REST, SOAP, Kafka, Rabbit). */
export type TintColor = "blue" | "green" | "amber" | "violet" | "rose";

const TONES: Record<"neutral" | TintColor, string> = {
  neutral: "border-line text-muted",
  blue: "border-accent/45 text-accent",
  green: "border-tint-green/45 text-tint-green",
  amber: "border-tint-amber/50 text-tint-amber",
  violet: "border-tint-violet/45 text-tint-violet",
  rose: "border-tint-rose/45 text-tint-rose",
};

export function Badge(props: { children: ReactNode; tone?: "neutral" | TintColor }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 font-mono text-[11px] leading-4 ${TONES[props.tone ?? "neutral"]}`}
    >
      {props.children}
    </span>
  );
}
export function Button(props: {
  children: ReactNode;
  onClick?: () => void;
  variant?: "primary" | "secondary" | "ghost" | "danger";
  type?: "button" | "submit";
  disabled?: boolean;
  ariaLabel?: string;
  icon?: IconName;
}) {
  const base =
    "inline-flex h-9 shrink-0 items-center justify-center gap-1.5 rounded-lg px-3 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50";
  const styles = {
    primary: "bg-accent text-bg hover:bg-accent/90 shadow-glow",
    secondary: "border border-line bg-surface hover:bg-raised",
    ghost: "text-muted hover:bg-raised hover:text-ink",
    danger: "bg-danger text-bg hover:opacity-90",
  } as const;
  return (
    <button
      type={props.type ?? "button"}
      onClick={props.onClick}
      disabled={props.disabled}
      aria-label={props.ariaLabel}
      className={`${base} ${styles[props.variant ?? "secondary"]}`}
    >
      {props.icon && <Icon name={props.icon} className="h-4 w-4" />}
      {props.children}
    </button>
  );
}

export function IconButton(props: {
  label: string;
  icon: IconName;
  onClick?: () => void;
  variant?: "ghost" | "danger" | "accent";
  disabled?: boolean;
  className?: string;
}) {
  const tone =
    props.variant === "danger"
      ? "text-danger hover:bg-danger/10"
      : props.variant === "accent"
        ? "text-accent hover:bg-accent/10"
        : "text-muted hover:bg-raised hover:text-ink";
  return (
    <button
      type="button"
      aria-label={props.label}
      title={props.label}
      onClick={props.onClick}
      disabled={props.disabled}
      className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg transition-colors disabled:pointer-events-none disabled:opacity-40 ${tone} ${props.className ?? ""}`}
    >
      <Icon name={props.icon} className="h-4 w-4" />
    </button>
  );
}

export function LinkButton(props: { to: string; children: ReactNode; ariaLabel?: string; icon?: IconName }) {
  return (
    <Link
      to={props.to}
      aria-label={props.ariaLabel}
      className="inline-flex h-9 shrink-0 items-center justify-center gap-1.5 rounded-lg border border-line bg-surface px-3 text-sm font-medium transition-colors hover:bg-raised"
    >
      {props.icon && <Icon name={props.icon} className="h-4 w-4" />}
      {props.children}
    </Link>
  );
}

/** Ołówek przy nazwie klikalnego elementu: znak, że prowadzi do szczegółów/edycji tego elementu. */
export function Pencil(props: { className?: string }) {
  return <Icon name="pencil" className={props.className ?? "h-3.5 w-3.5 shrink-0 text-muted"} />;
}

/** Hiperlink do szczegółów/edycji elementu: nazwa z ołówkiem. */
export function PencilLink(props: { to: string; children: ReactNode; className?: string; ariaLabel?: string }) {
  return (
    <Link
      to={props.to}
      aria-label={props.ariaLabel}
      className={`inline-flex items-center gap-1.5 ${props.className ?? "font-medium hover:underline"}`}
    >
      <span className="min-w-0">{props.children}</span>
      <Pencil />
    </Link>
  );
}

/** Iconka (i): po najechaniu albo focusie pokazuje ludzkie wyjaśnienie parametrów sekcji. */
export function InfoTooltip(props: { entries: { term: string; text: string }[]; ariaLabel?: string }) {
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);
  const ref = useRef<HTMLButtonElement>(null);
  const show = () => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    setPos({ left: Math.max(8, Math.min(r.left, window.innerWidth - 336)), top: r.bottom + 6 });
  };
  const hide = () => setPos(null);
  return (
    <>
      <button
        ref={ref}
        type="button"
        aria-label={props.ariaLabel}
        onMouseEnter={show}
        onMouseLeave={hide}
        onFocus={show}
        onBlur={hide}
        className="flex h-5 w-5 items-center justify-center rounded-full text-muted transition-colors hover:bg-raised hover:text-ink"
      >
        <Icon name="info" className="h-4 w-4" />
      </button>
      {pos && (
        <div
          role="tooltip"
          style={{ left: pos.left, top: pos.top }}
          className="fixed z-50 w-80 rounded-lg border border-line bg-raised p-3 text-left text-xs leading-relaxed text-ink shadow-lg"
        >
          <dl className="grid gap-1.5">
            {props.entries.map((e) => (
              <div key={e.term}>
                <dt className="font-medium">{e.term}</dt>
                <dd className="text-muted">{e.text}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </>
  );
}

/** Pole wyłączone (np. usługa tylko do podglądu) wygląda inaczej od razu: szare tło, przerywana ramka. */
const inputClass =
  "w-full rounded-lg border border-field bg-surface px-3 py-2 text-sm text-ink placeholder:text-muted transition-colors focus:border-accent focus:outline-none aria-[invalid=true]:border-danger disabled:cursor-not-allowed disabled:border-dashed disabled:bg-raised disabled:text-muted";

/** Pole formularza: zapisuje przy każdym znaku (do formularzy w modalach).
 * `error` oznacza pole, które nie przeszło walidacji po stronie serwera: czerwona ramka (`aria-invalid`) i komunikat pod polem. */
export function Field(props: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  number?: boolean;
  disabled?: boolean;
  error?: string;
  /** Wartość ukryta przy wpisywaniu (sekret, hasło). */
  password?: boolean;
}) {
  return (
    <>
      <label className="block text-sm">
        <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-muted">
          {props.label}
        </span>
        <input
          className={inputClass}
          name={props.label}
          type={props.password ? "password" : undefined}
          autoComplete={props.password ? "new-password" : undefined}
          value={props.value}
          placeholder={props.placeholder}
          inputMode={props.number ? "numeric" : undefined}
          disabled={props.disabled}
          aria-invalid={props.error ? true : undefined}
          onChange={(e) => props.onChange(e.target.value)}
        />
      </label>
      {props.error && <p className="mt-1 text-xs text-danger">{props.error}</p>}
    </>
  );
}

/** Pole wielowierszowe (JSON, definicje). */
export function Area(props: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  rows?: number;
  disabled?: boolean;
}) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-muted">
        {props.label}
      </span>
      <textarea
        className={`${inputClass} font-mono text-xs`}
        name={props.label}
        value={props.value}
        rows={props.rows ?? 8}
        disabled={props.disabled}
        onChange={(e) => props.onChange(e.target.value)}
      />
    </label>
  );
}
/** Pole z zapisem dopiero po wyjsciu z pola — do edycji w miejscu na szczegółach.
 * Etykieta bez ołówka (ołówek to znak linku do szczegółów/edycji elementu).
 * Pole wyłączone ma w etykiecie kłódkę: znak, że wartość jest tylko do podglądu. */
export function TextField(props: {
  label: string;
  value: string;
  onCommit: (value: string) => void;
  number?: boolean;
  multiline?: boolean;
  /** Wysokość pola wielowierszowego (domyślnie 8). */
  rows?: number;
  /** Pole wielowierszowe bez czcionki stałej szerokości (zwykły tekst, nie JSON). */
  prose?: boolean;
  hint?: string;
  disabled?: boolean;
}) {
  const [draft, setDraft] = useState(props.value);
  const focused = useRef(false);
  useEffect(() => {
    if (!focused.current) setDraft(props.value);
  }, [props.value]);
  const commit = () => {
    if (!props.disabled && draft !== props.value) props.onCommit(draft);
  };
  const common = {
    value: draft,
    name: props.label,
    disabled: props.disabled,
    onChange: (e: { target: { value: string } }) => setDraft(e.target.value),
    onFocus: () => {
      focused.current = true;
    },
    onBlur: () => {
      focused.current = false;
      commit();
    },
    className: `${inputClass} ${props.multiline && !props.prose ? "font-mono text-xs" : ""}`,
  };
  return (
    <label className="block text-sm">
      <span className="mb-1 flex items-center gap-1 text-xs font-medium uppercase tracking-wide text-muted">
        {props.disabled && <Icon name="lock" className="h-3.5 w-3.5 shrink-0" />}
        {props.label}
      </span>
      {props.multiline ? (
        <textarea {...common} rows={props.rows ?? 8} />
      ) : (
        <input
          {...common}
          inputMode={props.number ? "numeric" : undefined}
          onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
        />
      )}
      {props.hint && <span className="mt-1 block text-xs text-muted">{props.hint}</span>}
    </label>
  );
}

export function SwitchField(props: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  hint?: string;
  disabled?: boolean;
  /** Etykieta tylko dla asystentów (w kolumnie tabeli nagłówek kolumny mówi, co to za przełącznik). */
  labelVisible?: boolean;
  /** Komunikat błędu walidacji pod przełącznikiem i czerwone podkreślenie (widoczna etykieta). */
  error?: string;
}) {
  const visible = props.labelVisible !== false;
  return (
    <label
      className={
        visible
          ? `block rounded-lg px-1 py-1.5 text-sm ${props.error ? "border border-danger/40 bg-danger/5" : ""}`
          : "inline-flex"
      }
    >
      <span className="flex items-center justify-between gap-3">
        {visible && (
          <span className="min-w-0">
            <span className="block">{props.label}</span>
            {props.hint && <span className="block text-xs text-muted">{props.hint}</span>}
          </span>
        )}
        <input
          type="checkbox"
          role="switch"
          aria-label={props.label}
          checked={props.checked}
          disabled={props.disabled}
          onChange={(e) => props.onChange(e.target.checked)}
          className="relative h-5 w-9 shrink-0 appearance-none rounded-full border border-line bg-raised transition checked:border-accent checked:bg-accent after:absolute after:left-0.5 after:top-0.5 after:h-3.5 after:w-3.5 after:rounded-full after:bg-surface after:transition checked:after:translate-x-4 disabled:cursor-not-allowed disabled:opacity-60"
        />
      </span>
      {visible && props.error && <span className="mt-1 block text-xs text-danger">{props.error}</span>}
    </label>
  );
}

export function ChipsSelect(props: {
  label: string;
  options: string[];
  value: string;
  onSelect: (value: string) => void;
  disabled?: boolean;
  /** Komunikat błędu walidacji pod grupą chipów i czerwona ramka grupy. */
  error?: string;
}) {
  return (
    <div className="text-sm">
      <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-muted">
        {props.label}
      </span>
      <div
        className={`flex flex-wrap gap-1 ${props.error ? "rounded-lg bg-danger/5 p-1 ring-1 ring-danger/40" : ""}`}
        role="radiogroup"
        aria-label={props.label}
      >
        {props.options.map((opt) => (
          <button
            key={opt}
            type="button"
            role="radio"
            aria-checked={props.value === opt}
            disabled={props.disabled}
            onClick={() => !props.disabled && props.onSelect(opt)}
            className={`rounded-full border px-2.5 py-1 text-xs transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${
              props.value === opt
                ? "border-accent bg-accent text-bg"
                : "border-line bg-bg text-ink hover:bg-raised"
            }`}
          >
            {opt}
          </button>
        ))}
      </div>
      {props.error && <p className="mt-1 text-xs text-danger">{props.error}</p>}
    </div>
  );
}

/** Pozycja do wyboru w `LookupField`: wartość zapisywana i etykieta pokazywana człowiekowi. */
export type LookupOption = { value: string; label: string; hint?: string };

/** Pole wyboru z wyszukiwaniem (lookup): wpisany tekst odpytuje `search`, lista podpowiedzi pod polem
 * (strzałki + Enter albo klik), krzyżyk czyści wybór. Pole zamknięte pokazuje etykietę wybranej
 * pozycji — `resolve` zamienia zapisaną wartość (np. id rekordu) na etykietę. Bez wywołań API:
 * źródło pozycji podaje ekran. Lista w przepływie strony, nie nakładka — nie ucina się w `Modal`. */
export function LookupField(props: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  search: (query: string) => Promise<LookupOption[]>;
  resolve?: (value: string) => Promise<LookupOption | null>;
  placeholder?: string;
  disabled?: boolean;
  error?: string;
}) {
  const listId = useId();
  const [selected, setSelected] = useState<LookupOption | null>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [options, setOptions] = useState<LookupOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(0);
  const { search, resolve, value } = props;
  // etykieta zapisanej wartości: z ostatniego wyboru albo z `resolve`, w ostateczności sama wartość
  useEffect(() => {
    if (!value) return setSelected(null);
    if (selected?.value === value) return;
    let live = true;
    const fallback = { value, label: value };
    if (!resolve) setSelected(fallback);
    else
      void resolve(value)
        .then((o) => live && setSelected(o ?? fallback))
        .catch(() => live && setSelected(fallback));
    return () => {
      live = false;
    };
  }, [value]);
  // podpowiedzi z opóźnieniem po ostatnim znaku; odpowiedź na starsze zapytanie jest pomijana
  useEffect(() => {
    if (!open) return;
    let live = true;
    setLoading(true);
    const timer = setTimeout(() => {
      void search(query)
        .then((rows) => live && (setOptions(rows), setActive(0)))
        .catch(() => live && setOptions([]))
        .finally(() => live && setLoading(false));
    }, 200);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [open, query]);
  const choose = (o: LookupOption) => {
    setSelected(o);
    setOpen(false);
    props.onChange(o.value);
  };
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) return setOpen(true);
      const step = e.key === "ArrowDown" ? 1 : -1;
      setActive((i) => (options.length ? (i + step + options.length) % options.length : 0));
    } else if (e.key === "Enter" && open) {
      // Enter wybiera podpowiedź zamiast wysyłać formularz okna
      e.preventDefault();
      if (options[active]) choose(options[active]);
    } else if (e.key === "Escape" && open) {
      // Escape zamyka listę, nie całe okno
      e.preventDefault();
      setOpen(false);
    }
  };
  const optionId = (i: number) => `${listId}-${i}`;
  return (
    <div className="text-sm">
      <label className="block">
        <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-muted">
          {props.label}
        </span>
        <span className="relative block">
          <Icon
            name="search"
            className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted"
          />
          <input
            className={`${inputClass} pl-8 ${props.value ? "pr-8" : ""}`}
            name={props.label}
            role="combobox"
            autoComplete="off"
            aria-expanded={open}
            aria-controls={listId}
            aria-autocomplete="list"
            aria-activedescendant={open && options[active] ? optionId(active) : undefined}
            aria-invalid={props.error ? true : undefined}
            placeholder={props.placeholder ?? t("common.search")}
            disabled={props.disabled}
            value={open ? query : (selected?.label ?? props.value)}
            onFocus={() => {
              setQuery("");
              setOpen(true);
            }}
            onBlur={() => setOpen(false)}
            onChange={(e) => {
              setQuery(e.target.value);
              setOpen(true);
            }}
            onKeyDown={onKey}
          />
          {props.value && !props.disabled && (
            <button
              type="button"
              aria-label={`${t("common.clear")}: ${props.label}`}
              title={t("common.clear")}
              // mousedown, nie click: pole nie traci fokusu przed wyczyszczeniem
              onMouseDown={(e) => {
                e.preventDefault();
                setSelected(null);
                props.onChange("");
              }}
              className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded p-1 text-muted hover:bg-raised hover:text-ink"
            >
              <Icon name="close" className="h-3.5 w-3.5" />
            </button>
          )}
        </span>
      </label>
      {open && (
        <ul
          id={listId}
          role="listbox"
          aria-label={props.label}
          className="mt-1 max-h-60 overflow-auto rounded-lg border border-line bg-surface p-1 shadow-lg"
        >
          {options.length === 0 ? (
            <li className="px-2 py-1.5 text-xs text-muted">{loading ? "…" : t("common.noMatches")}</li>
          ) : (
            options.map((o, i) => (
              <li
                key={o.value}
                id={optionId(i)}
                role="option"
                aria-selected={i === active}
                // mousedown, nie click: wybór przed blur pola, które zamyka listę
                onMouseDown={(e) => {
                  e.preventDefault();
                  choose(o);
                }}
                onMouseEnter={() => setActive(i)}
                className={`cursor-pointer rounded-md px-2 py-1.5 ${i === active ? "bg-raised" : ""} ${
                  o.value === props.value ? "font-medium text-accent" : "text-ink"
                }`}
              >
                <span className="block truncate">{o.label}</span>
                {o.hint && <span className="block truncate text-xs text-muted">{o.hint}</span>}
              </li>
            ))
          )}
        </ul>
      )}
      {props.error && <p className="mt-1 text-xs text-danger">{props.error}</p>}
    </div>
  );
}

export function ToggleList(props: {
  label: string;
  /** `hint` — krótki opis pod etykietą (nie wchodzi w dostępną nazwę pola). */
  options: { key: string; label: string; hint?: string }[];
  selected: string[];
  onToggle: (key: string, on: boolean) => void;
}) {
  const base = useId();
  return (
    <fieldset className="text-sm">
      <legend className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">
        {props.label}
      </legend>
      <div className="grid gap-1">
        {props.options.map((opt) => (
          <div key={opt.key} className="flex items-start gap-2">
            <input
              id={`${base}-${opt.key}`}
              type="checkbox"
              className="mt-1"
              checked={props.selected.includes(opt.key)}
              onChange={(e) => props.onToggle(opt.key, e.target.checked)}
            />
            <div className="min-w-0">
              <label htmlFor={`${base}-${opt.key}`}>{opt.label}</label>
              {opt.hint && <p className="text-xs text-muted">{opt.hint}</p>}
            </div>
          </div>
        ))}
      </div>
    </fieldset>
  );
}

/** Adres w czcionce stałej szerokości z przyciskiem „Kopiuj”. */
export function CopyText(props: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <span className="inline-flex min-w-0 items-center gap-1">
      <code className="min-w-0 break-all rounded bg-raised px-1.5 py-0.5 text-xs">{props.text}</code>
      <button
        type="button"
        aria-label={`${t("common.copy")}: ${props.label ?? props.text}`}
        title={copied ? t("common.copied") : t("common.copy")}
        className="shrink-0 rounded p-1 text-muted transition-colors hover:bg-raised hover:text-ink"
        onClick={(e) => {
          e.stopPropagation();
          void navigator.clipboard?.writeText(props.text);
          setCopied(true);
        }}
      >
        <Icon name={copied ? "check" : "copy"} className="h-3.5 w-3.5" />
      </button>
    </span>
  );
}

