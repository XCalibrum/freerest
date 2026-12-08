/** packages: galeria paczek startowych, podgląd zawartości, instalacja i import z JSON. */

import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { api, apiMessage } from "../../shared/api";
import { downloadJson } from "../../shared/download";
import { getLang, registerMessages, t } from "../../shared/i18n";
import {
  Area,
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  Modal,
  Page,
  Tile,
  TileGrid,
} from "../design_system";

registerMessages({
  "pk.add": "Wczytaj paczkę",
  "pk.file": "Plik paczki (.json)",
  "pk.orPaste": "albo wklej zawartość poniżej",
  "pk.search": "Szukaj paczki",
  "pk.noHits": "Brak paczek pasujących do szukania.",
  "pk.download": "Pobierz plik",
  "pk.json": "Zawartość paczki",
  "pk.install": "Zainstaluj",
  "pk.copy": "Kopiuj JSON",
  "pk.badJson": "Paczka musi być poprawnym JSON.",
  "pk.info": "Instalacja podmienia system o tym samym kluczu.",
  "pk.content": "Zawartość",
  "pk.installed": "zainstalowana",
  "pk.notInstalled": "niezainstalowana",
});

export type Seed = {
  slug: string;
  name: string;
  description: string;
  installed: boolean;
  installed_at: string | null;
};
export type PackageBody = {
  system?: { slug?: string; name?: string; description?: string };
  objects?: unknown[];
  services?: unknown[];
  endpoints?: unknown[];
  topics?: unknown[];
  queues?: unknown[];
  installed?: boolean;
  installed_at?: string | null;
};

export function PackagesListPage() {
  const [seeds, setSeeds] = useState<Seed[]>([]);
  const [adding, setAdding] = useState(false);
  const [json, setJson] = useState("");
  const [error, setError] = useState("");
  const [q, setQ] = useState("");
  const navigate = useNavigate();
  const load = () => void api<Seed[]>("/api/packages").then(setSeeds);
  useEffect(load, []);
  const importPackage = async () => {
    let body: unknown;
    try {
      body = JSON.parse(json || "{}");
    } catch {
      setError(t("pk.badJson"));
      return;
    }
    try {
      const out = await api<{ slug?: string }>("/api/packages/import", { method: "POST", json: body });
      setError("");
      setJson("");
      setAdding(false);
      if (out?.slug) navigate(`/systemy/${out.slug}`);
      else load();
    } catch (e) {
      setError(apiMessage(e));
    }
  };
  const readFile = (file: File | undefined) => {
    if (!file) return;
    void file.text().then(setJson);
  };
  const needle = q.trim().toLowerCase();
  const shown = needle
    ? seeds.filter((s) => `${s.name} ${s.slug} ${s.description}`.toLowerCase().includes(needle))
    : seeds;
  return (
    <Page
      actions={
        <Button variant="primary" icon="plus" onClick={() => setAdding(true)}>
          {t("pk.add")}
        </Button>
      }
    >
      <div className="mb-4 max-w-md">
        <Field label={t("pk.search")} value={q} onChange={setQ} />
      </div>
      {shown.length === 0 ? (
        <EmptyState label={seeds.length === 0 ? t("common.empty") : t("pk.noHits")} icon="packages" />
      ) : (
        <TileGrid>
          {shown.map((s) => (
            <Tile
              key={s.slug}
              to={`/paczki/${s.slug}`}
              title={s.name}
              subtitle={s.installed_at ? `${s.description || s.slug} · ${s.installed_at}` : s.description || s.slug}
              badge={s.installed ? t("pk.installed") : t("pk.notInstalled")}
              tone={s.installed ? "green" : "neutral"}
              icon="packages"
            />
          ))}
        </TileGrid>
      )}
      {adding && (
        <Modal
          title={t("pk.add")}
          submitLabel={t("pk.add")}
          onClose={() => setAdding(false)}
          onSubmit={() => void importPackage()}
        >
          <label className="block text-sm">
            <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-muted">{t("pk.file")}</span>
            <input
              type="file"
              accept=".json,application/json"
              aria-label={t("pk.file")}
              onChange={(e) => readFile(e.target.files?.[0])}
              className="block w-full text-sm file:mr-3 file:rounded-lg file:border file:border-line file:bg-surface file:px-3 file:py-1.5 file:text-sm hover:file:bg-raised"
            />
          </label>
          <p className="text-xs text-muted">{t("pk.orPaste")}</p>
          <Area label={t("pk.json")} value={json} onChange={setJson} rows={12} />
          {error && <p className="text-sm text-danger">{error}</p>}
        </Modal>
      )}
    </Page>
  );
}

export function PackageDetailPage() {
  const { slug } = useParams();
  const navigate = useNavigate();
  const [pkg, setPkg] = useState<PackageBody | null>(null);
  const [copied, setCopied] = useState("");
  const load = () => {
    if (!slug) return;
    void api<PackageBody>(`/api/packages/${slug}`).then(setPkg);
  };
  useEffect(load, [slug]);
  const install = async () => {
    await api(`/api/packages/${slug}/install`, { method: "POST" });
    load();
    navigate(`/systemy/${slug}`);
  };
  // Stan instalacji nie jest częścią zawartości paczki, pokazujemy go osobno.
  const content = pkg
    ? Object.fromEntries(
        Object.entries(pkg).filter(([k]) => k !== "installed" && k !== "installed_at"),
      )
    : {};
  const text = JSON.stringify(content, null, 2);
  const installedAt = pkg?.installed_at ? new Date(pkg.installed_at).toLocaleString(getLang()) : "";
  return (
    <Page
      title={pkg?.system?.name ?? slug}
      subtitle={t("pk.info")}
      crumbs={[
        { label: t("nav.packages"), to: "/paczki" },
        { label: pkg?.system?.name ?? slug ?? "" },
      ]}
      actions={
        <div className="flex items-center gap-2">
          <Badge tone={pkg?.installed ? "green" : "neutral"}>
            {pkg?.installed ? `${t("pk.installed")}${installedAt ? ` · ${installedAt}` : ""}` : t("pk.notInstalled")}
          </Badge>
          <Button
            icon="copy"
            onClick={() => {
              void navigator.clipboard.writeText(text);
              setCopied(t("pk.copy"));
            }}
          >
            {t("pk.copy")}
          </Button>
          <Button icon="download" onClick={() => downloadJson(`${slug}.freerest.json`, content)}>
            {t("pk.download")}
          </Button>
          <Button variant="primary" icon="packages" onClick={() => void install()}>
            {t("pk.install")}
          </Button>
        </div>
      }
    >
      <Card title={t("pk.content")} subtitle={pkg?.system?.description}>
        <pre className="overflow-x-auto rounded-lg bg-raised p-3 font-mono text-xs">{text}</pre>
        {copied && (
          <p className="mt-2 text-xs text-muted">
            {t("pk.copy")}: <code>{copied}</code>
          </p>
        )}
      </Card>
    </Page>
  );
}
