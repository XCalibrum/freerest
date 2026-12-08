/** Jeden kierunek połączenia (żądanie albo odpowiedź): reguły mappingu albo arkusz XSLT z podglądem. */

import { useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { t } from "../../shared/i18n";
import { Area, Button, Card, ErrorNote, LinkButton } from "../design_system";
import type { Connector, Route, Xslt } from "./types";
import "./messages";

export type Direction = "zadanie" | "odpowiedz";

const STARTER = `<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <xsl:template match="/*">
    <result>
      <xsl:copy-of select="node()"/>
    </result>
  </xsl:template>
</xsl:stylesheet>
`;

type Preview = { input: string; output: string; payload: unknown };

function Code(props: { label: string; text: string }) {
  return (
    <figure className="min-w-0">
      <figcaption className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">{props.label}</figcaption>
      <pre className="max-h-64 overflow-auto rounded-lg bg-raised p-2 text-xs">{props.text}</pre>
    </figure>
  );
}

/** XML z wcięciami (tylko do podglądu). */
function pretty(xml: string): string {
  let depth = 0;
  return xml
    .replace(/>\s*</g, ">\n<")
    .split("\n")
    .map((line) => {
      if (line.startsWith("</")) depth = Math.max(0, depth - 1);
      const out = `${"  ".repeat(depth)}${line}`;
      if (/^<[^/!?][^>]*>$/.test(line) && !line.endsWith("/>")) depth += 1;
      return out;
    })
    .join("\n");
}

function FileButton(props: { label: string; onFile: (sheet: Xslt) => void }) {
  return (
    <label className="cursor-pointer rounded-lg border border-line px-3 py-1.5 text-sm hover:bg-raised">
      {props.label}
      <input
        type="file"
        accept=".xsl,.xslt,.xml"
        className="sr-only"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) void file.text().then((content) => props.onFile({ name: file.name, content }));
        }}
      />
    </label>
  );
}

export function MappingCard(props: {
  conn: Connector;
  route: Route;
  direction: Direction;
  from: string;
  to: string;
  onSave: (route: Route) => Promise<string>;
}) {
  const { conn, route, direction } = props;
  const request = direction === "zadanie";
  const rulesKey = request ? ("request_mapping" as const) : ("response_mapping" as const);
  const xsltKey = request ? ("request_xslt" as const) : ("response_xslt" as const);
  const saved = route[xsltKey];
  const [draft, setDraft] = useState<string | null>(saved?.content ?? null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState("");
  useEffect(() => setDraft(saved?.content ?? null), [saved?.content]);
  const rules = route[rulesKey].length;
  const warnings = conn.warnings.filter((w) => w.operation === route.exposed_op && w.mapping === rulesKey).length;
  const title = t(`conn.mapping.${direction}`);

  const save = async (sheet: Xslt) => setError(await props.onSave({ ...route, [xsltKey]: sheet }));
  const remove = async () => {
    if (saved) {
      const next = { ...route };
      delete next[xsltKey];
      const message = await props.onSave(next);
      setError(message);
      if (message) return;
    }
    setDraft(null);
    setPreview(null);
  };
  const run = async (content: string) => {
    try {
      setPreview(await api<Preview>(`/api/connectors/${conn.slug}/xslt/${route.exposed_op}/${direction}`, { method: "POST", json: { content } }));
      setError("");
    } catch (e) {
      setPreview(null);
      setError(apiMessage(e));
    }
  };
  return (
    <Card title={title} subtitle={`${props.from} → ${props.to}`} tone={request ? "blue" : "green"} collapsible storageKey={`conn.route.${direction}`}>
      <div className="grid gap-3">
        {error && <ErrorNote label={error} />}
        {draft === null ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className="min-w-0 flex-1 text-sm text-muted">
              {rules ? `${rules} ${t("conn.rules")} · ${warnings} ${t("conn.warnings")}` : t(`conn.mapping.${direction}.none`)}
            </span>
            <LinkButton to={`/lacznik/${conn.slug}/polaczenie/${route.exposed_op}/mapowanie/${direction}`} icon="pencil">
              {t("conn.openEditor")}
            </LinkButton>
            <Button
              variant="ghost"
              icon="plus"
              ariaLabel={`${t("conn.xslt.write")}: ${title}`}
              onClick={() => {
                setDraft(STARTER);
                void run("");
              }}
            >
              {t("conn.xslt.write")}
            </Button>
            <FileButton label={t("conn.xslt.upload")} onFile={(sheet) => void save(sheet)} />
          </div>
        ) : (
          <>
            <p className="text-sm text-muted">
              {saved ? `${t("conn.xslt.file")}: ${saved.name}` : t("conn.xslt.unsaved")}
              {rules > 0 && ` · ${t("conn.xslt.replacesRules")}`}
            </p>
            <Area label={`${t("conn.xslt.sheet")}: ${title}`} value={draft} onChange={setDraft} rows={14} />
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="primary" icon="check" onClick={() => void save({ name: saved?.name ?? "mapping.xsl", content: draft })}>
                {t("conn.xslt.save")}
              </Button>
              <Button icon="send" onClick={() => void run(draft)}>
                {t("conn.xslt.preview")}
              </Button>
              <FileButton label={t("conn.xslt.upload")} onFile={(sheet) => void save(sheet)} />
              <Button variant="ghost" icon="trash" onClick={() => void remove()}>
                {t("conn.xslt.remove")}
              </Button>
            </div>
          </>
        )}
        {draft !== null && preview && (
          <div className="grid gap-3 lg:grid-cols-2">
            <Code label={t("conn.xslt.input")} text={pretty(preview.input)} />
            {preview.output && (
              <Code label={t("conn.xslt.output")} text={preview.payload === null ? pretty(preview.output) : JSON.stringify(preview.payload, null, 2)} />
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
