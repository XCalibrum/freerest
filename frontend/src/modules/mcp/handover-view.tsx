/** Sekcja „do przekopiowania”: adres, komplet informacji i jego podgląd (do zaznaczenia ręcznie). */

import { useEffect, useState } from "react";
import { t } from "../../shared/i18n";
import { Button, CopyText } from "../design_system";
import type { McpServer } from ".";
import { clientConfig, copy, handover } from "./handover";

export function Handover(props: { slug: string; server: McpServer }) {
  const [copied, setCopied] = useState("");
  const text = handover(props.slug, props.server);
  useEffect(() => setCopied(""), [text]);
  const button = (label: string, value: string) => (
    <Button icon={copied === label ? "check" : "copy"} onClick={() => void copy(value).then((ok) => setCopied(ok ? label : ""))}>
      {label}
    </Button>
  );
  return (
    <div className="grid gap-2">
      <p className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-muted">{t("mcp.url")}</span>
        <CopyText text={props.server.url} />
      </p>
      <div className="flex flex-wrap gap-2">
        {button(t("mcp.copyAll"), text)}
        {button(t("mcp.copyConfig"), clientConfig(props.slug, props.server))}
      </div>
      <details>
        <summary className="cursor-pointer text-sm">{t("mcp.preview")}</summary>
        <pre className="overflow-x-auto whitespace-pre-wrap break-all rounded bg-raised p-2 text-xs">{text}</pre>
      </details>
    </div>
  );
}
