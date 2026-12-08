/** Okno „Importuj łącznik”: plik z „Eksportuj” (albo wklejony JSON) → `POST /api/packages/import`. */

import { useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { t } from "../../shared/i18n";
import { Area, ErrorNote, Modal } from "../design_system";
import "./messages";

type Imported = { slug: string; warnings: string[] };

export function ImportModal(props: { onClose: () => void; onImported: (out: Imported) => void }) {
  const [json, setJson] = useState("");
  const [error, setError] = useState("");
  const submit = async () => {
    let connectors: unknown;
    try {
      connectors = (JSON.parse(json) as { connectors?: unknown }).connectors;
    } catch {
      setError(t("conn.import.badJson"));
      return;
    }
    if (!Array.isArray(connectors) || connectors.length === 0) {
      setError(t("conn.import.none"));
      return;
    }
    try {
      // tylko łączniki: system z pełnej paczki wczytuje się na ekranie paczek
      props.onImported(await api<Imported>("/api/packages/import", { method: "POST", json: { connectors } }));
    } catch (e) {
      setError(apiMessage(e));
    }
  };
  return (
    <Modal title={t("conn.import")} submitLabel={t("conn.import")} onClose={props.onClose} onSubmit={() => void submit()}>
      <label className="block text-sm">
        <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-muted">{t("conn.import.file")}</span>
        <input
          type="file"
          accept=".json,application/json"
          aria-label={t("conn.import.file")}
          onChange={(e) => void e.target.files?.[0]?.text().then(setJson)}
          className="block w-full text-sm file:mr-3 file:rounded-lg file:border file:border-line file:bg-surface file:px-3 file:py-1.5 file:text-sm hover:file:bg-raised"
        />
      </label>
      <Area label={t("conn.import.json")} value={json} onChange={setJson} rows={12} />
      <p className="text-sm text-muted">{t("conn.import.hint")}</p>
      {error && <ErrorNote label={error} />}
    </Modal>
  );
}
