/** Poświadczenie systemu docelowego i „Test operacji” C. */

import { useEffect, useRef, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { t } from "../../shared/i18n";
import { Area, Badge, Button, ErrorNote, LinkButton, Modal, Pager, Row, RowList } from "../design_system";
import { useCredentials, type Credential } from "../credentials";

type TestResult = { outcome: string; status: number; body: unknown; message: string; duration_ms: number };

const PAGE = 20;

/** Okno wyboru poświadczenia: wyszukiwanie po nazwie i rodzaju, stronicowanie (poświadczeń bywają setki). */
function CredentialDialog(props: { items: Credential[]; value: string; onSelect: (id: string) => void; onClose: () => void }) {
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  // po `showModal` (efekt dziecka) kursor od razu w wyszukiwarce
  const search = useRef<HTMLInputElement>(null);
  useEffect(() => search.current?.focus(), []);
  const needle = query.trim().toLowerCase();
  const found = props.items.filter((c) => `${c.name} ${t(`cred.kind.${c.kind}`)}`.toLowerCase().includes(needle));
  return (
    <Modal title={t("conn.pickCredential")} onClose={props.onClose} wide>
      <input
        type="search"
        ref={search}
        aria-label={t("conn.searchCredential")}
        placeholder={t("conn.searchCredential")}
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
          setPage(0);
        }}
        className="w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm"
      />
      <div className="rounded-lg border border-line">
        <RowList>
          {!needle && page === 0 && <Row title={t("conn.noCredential")} badge={props.value ? undefined : t("conn.selected")} onClick={() => props.onSelect("")} />}
          {found.slice(page * PAGE, (page + 1) * PAGE).map((c) => (
            <Row
              key={c.id}
              title={c.name}
              subtitle={t(`cred.kind.${c.kind}`)}
              badge={c.id === props.value ? t("conn.selected") : undefined}
              onClick={() => props.onSelect(c.id)}
            />
          ))}
        </RowList>
        {needle && found.length === 0 && <p className="px-4 py-3 text-sm text-muted">{t("common.noMatches")}</p>}
        <Pager page={page} pageSize={PAGE} total={found.length} onPage={setPage} />
      </div>
      <div>
        <LinkButton to="/lacznik/poswiadczenia" icon="plus">
          {t("conn.addCredential")}
        </LinkButton>
      </div>
    </Modal>
  );
}

export function CredentialPicker(props: { value: string; onSelect: (id: string) => void }) {
  const { items, reload } = useCredentials();
  const [open, setOpen] = useState(false);
  const current = items.find((c) => c.id === props.value);
  const name = current?.name ?? t("conn.noCredential");
  return (
    <div className="text-sm">
      <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-muted">{t("conn.credential")}</span>
      <Button
        variant="secondary"
        icon="lock"
        ariaLabel={`${t("conn.pickCredential")}: ${name}`}
        onClick={() => {
          reload();
          setOpen(true);
        }}
      >
        {name}
      </Button>
      {open && (
        <CredentialDialog
          items={items}
          value={props.value}
          onClose={() => setOpen(false)}
          onSelect={(id) => {
            setOpen(false);
            if (id !== props.value) props.onSelect(id);
          }}
        />
      )}
    </div>
  );
}

/** „Test operacji” systemu docelowego: wywołanie C z przykładowym ciałem, bez mappingu. */
export function TargetTest(props: { slug: string; opId: string; sample: unknown; pathParams: string[] }) {
  const [payload, setPayload] = useState(props.sample === undefined || props.sample === null ? "" : JSON.stringify(props.sample, null, 2));
  const [path, setPath] = useState(JSON.stringify(Object.fromEntries(props.pathParams.map((p) => [p, ""])), null, 2));
  const [result, setResult] = useState<TestResult | null>(null);
  const [error, setError] = useState("");
  const test = async () => {
    let parsed: unknown;
    let params: unknown;
    try {
      parsed = payload.trim() ? JSON.parse(payload) : null;
      params = path.trim() ? JSON.parse(path) : {};
    } catch {
      setError(t("conn.badJson"));
      return;
    }
    try {
      setResult(
        await api<TestResult>(`/api/connectors/${props.slug}/test-target/${props.opId}`, { method: "POST", json: { payload: parsed, path: params } }),
      );
      setError("");
    } catch (e) {
      setError(apiMessage(e));
    }
  };
  return (
    <div className="grid gap-3">
      <div className="grid gap-3 lg:grid-cols-2">
        <Area label={t("conn.testPayload")} value={payload} onChange={setPayload} rows={5} />
        {props.pathParams.length > 0 && <Area label={t("conn.test.path")} value={path} onChange={setPath} rows={5} />}
      </div>
      <div>
        <Button icon="send" onClick={() => void test()}>
          {t("conn.testTarget")}
        </Button>
      </div>
      {error && <ErrorNote label={error} />}
      {result && (
        <div className="grid gap-2 text-sm" aria-label={t("conn.result")}>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={result.outcome === "ok" ? "green" : "rose"}>{result.outcome}</Badge>
            {result.status > 0 && <Badge>{`HTTP ${result.status}`}</Badge>}
            <span className="text-xs text-muted">{result.duration_ms} ms</span>
            {result.message && <span className="text-xs text-muted">{result.message}</span>}
          </div>
          <pre className="max-h-64 overflow-auto rounded-lg bg-raised p-2 text-xs">{JSON.stringify(result.body, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}
