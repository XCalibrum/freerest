/** Wiadomości rozmowy: treść użytkownika, odpowiedź agenta i wykonane działania. */

import { useState } from "react";
import { t } from "../../shared/i18n";
import { Icon } from "../design_system";
import type { Attachment, Block, Live, Message, ToolBlock } from "./data";
import { Markdown } from "./markdown";
import "./messages";

/** Tyle działań pod rząd pokazujemy od razu, dłuższa seria jest zwinięta. */
const OPEN_LIMIT = 3;
const SUMMARY_KEYS = ["name", "key", "slug", "kind", "file"];

function sizeLabel(size: number): string {
  if (size < 1024) return `${String(size)} B`;
  if (size < 1024 * 1024) return `${String(Math.round(size / 1024))} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

export function FileChip(props: { file: Attachment; onRemove?: () => void }) {
  return (
    <span className="inline-flex max-w-full items-center gap-1.5 rounded-lg border border-line bg-surface px-2 py-1 text-xs">
      <Icon name="file" className="h-3.5 w-3.5 shrink-0 text-muted" />
      <span className="truncate">{props.file.name}</span>
      <span className="shrink-0 text-muted">{sizeLabel(props.file.size)}</span>
      {props.onRemove && (
        <button
          type="button"
          aria-label={`${t("agent.removeFile")}: ${props.file.name}`}
          title={t("agent.removeFile")}
          onClick={props.onRemove}
          className="shrink-0 rounded p-0.5 text-muted hover:bg-raised hover:text-ink"
        >
          <Icon name="close" className="h-3 w-3" />
        </button>
      )}
    </span>
  );
}

function summary(input: Record<string, unknown>): string {
  const found = [...SUMMARY_KEYS, ...Object.keys(input)]
    .map((k) => input[k])
    .find((v) => typeof v === "string" && v);
  return typeof found === "string" ? found.slice(0, 80) : "";
}

function pretty(value: string): string {
  try {
    return JSON.stringify(JSON.parse(value), null, 2);
  } catch {
    return value;
  }
}

function Detail(props: { label: string; content: string }) {
  if (!props.content) return null;
  return (
    <div>
      <p className="mb-1 text-xs text-muted">{props.label}</p>
      <pre className="max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-raised p-2 text-xs">
        {props.content}
      </pre>
    </div>
  );
}

function ToolRow(props: { block: ToolBlock }) {
  const { block } = props;
  const [open, setOpen] = useState(false);
  return (
    <li>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-xs transition-colors hover:bg-raised"
      >
        {block.ok === null ? (
          <span className="h-3 w-3 shrink-0 animate-spin rounded-full border-2 border-accent border-t-transparent" />
        ) : (
          <Icon
            name={block.ok ? "check" : "close"}
            className={`h-3.5 w-3.5 shrink-0 ${block.ok ? "text-tint-green" : "text-danger"}`}
          />
        )}
        <span className="shrink-0 font-mono">{block.name}</span>
        <span className="min-w-0 flex-1 truncate text-muted">{summary(block.input)}</span>
        <Icon name="chevron" className={`h-3.5 w-3.5 shrink-0 text-muted ${open ? "rotate-90" : ""}`} />
      </button>
      {open && (
        <div className="grid gap-2 px-3 pb-3 pt-1">
          <Detail
            label={t("agent.input")}
            content={Object.keys(block.input).length ? JSON.stringify(block.input, null, 2) : ""}
          />
          <Detail label={t("agent.result")} content={pretty(block.result)} />
        </div>
      )}
    </li>
  );
}

function ToolGroup(props: { tools: ToolBlock[]; live: boolean }) {
  const [open, setOpen] = useState<boolean | null>(null);
  const { tools } = props;
  const failed = tools.filter((x) => x.ok === false).length;
  const long = tools.length > OPEN_LIMIT;
  const shown = !long || (open ?? props.live);
  return (
    <div className="overflow-hidden rounded-lg border border-line bg-surface">
      {long && (
        <button
          type="button"
          aria-expanded={shown}
          onClick={() => setOpen(!shown)}
          className="flex w-full items-center gap-2 px-3 py-2 text-left text-xs transition-colors hover:bg-raised"
        >
          <Icon name="settings" className="h-3.5 w-3.5 shrink-0 text-muted" />
          <span className="flex-1">
            {t("agent.actions")}: {tools.length}
            {failed > 0 && (
              <span className="text-muted">{` (${t("agent.failedActions")}: ${String(failed)})`}</span>
            )}
          </span>
          <Icon name="chevron" className={`h-3.5 w-3.5 shrink-0 text-muted ${shown ? "rotate-90" : ""}`} />
        </button>
      )}
      {shown && (
        <ul className={`divide-y divide-line ${long ? "border-t border-line" : ""}`}>
          {tools.map((tool) => (
            <ToolRow key={tool.id} block={tool} />
          ))}
        </ul>
      )}
    </div>
  );
}

/** Kolejne działania obok siebie tworzą jedną grupę. */
function grouped(blocks: Block[]): (string | ToolBlock[])[] {
  const out: (string | ToolBlock[])[] = [];
  for (const block of blocks) {
    const last = out.at(-1);
    if (block.type === "text") out.push(block.text);
    else if (Array.isArray(last)) last.push(block);
    else out.push([block]);
  }
  return out;
}

export function UserMessage(props: { message: Message }) {
  const { text, attachments } = props.message;
  return (
    <article aria-label={t("agent.you")} className="flex flex-col items-end gap-2">
      {attachments.length > 0 && (
        <div className="flex max-w-[85%] flex-wrap justify-end gap-1.5">
          {attachments.map((f) => (
            <FileChip key={f.name} file={f} />
          ))}
        </div>
      )}
      {text && (
        <p className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-fill-blue px-4 py-2.5 text-sm">
          {text}
        </p>
      )}
    </article>
  );
}

export function AgentMessage(props: { message: Message; live?: Live }) {
  const { message, live } = props;
  const parts = grouped(live ? live.blocks : message.blocks);
  return (
    <article aria-label={t("agent.agent")} className="grid min-w-0 gap-3 text-sm">
      {parts.map((part, i) =>
        typeof part === "string" ? (
          <Markdown key={i} text={part} />
        ) : (
          <ToolGroup key={i} tools={part} live={Boolean(live) && i === parts.length - 1} />
        ),
      )}
      {live?.partial && <Markdown text={live.partial} />}
      {live && (
        <p role="status" className="flex items-center gap-2 text-xs text-muted">
          <span className="h-2 w-2 animate-pulse rounded-full bg-accent" />
          {t(live.thinking ? "agent.thinking" : "agent.working")}
        </p>
      )}
      {message.status === "failed" && (
        <p className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2">{message.error}</p>
      )}
      {message.status === "cancelled" && <p className="text-xs text-muted">{t("agent.cancelled")}</p>}
    </article>
  );
}
