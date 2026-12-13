/** Markdown odpowiedzi agenta jako elementy React. Bez HTML z treści, więc nic się w niej nie wykona. */

import { Fragment, type ReactNode } from "react";
import { Link } from "react-router-dom";

const INLINE =
  /(`+)([\s\S]+?)\1|\[([^\]]+)\]\(([^()\s]*)\)|\*\*([\s\S]+?)\*\*|(?<![\w*])\*([^*\s](?:[^*]*[^*\s])?)\*(?![\w*])|(https?:\/\/[^\s<>()]+[^\s<>().,;:!?])/g;
const BACKEND = /^\/(api|mock|soap|connect|mcp)(\/|$)/;
const linkClass = "text-accent underline underline-offset-2 hover:opacity-80";

/** Ekran aplikacji to przejście bez przeładowania, http(s) nowa karta, inne schematy to sam tekst. */
function Anchor(props: { href: string; children: ReactNode }) {
  const { href, children } = props;
  if (href.startsWith("/") && !href.startsWith("//") && !BACKEND.test(href))
    return (
      <Link to={href} className={linkClass}>
        {children}
      </Link>
    );
  if (/^https?:\/\//i.test(href) || BACKEND.test(href))
    return (
      <a href={href} target="_blank" rel="noreferrer noopener" className={linkClass}>
        {children}
      </a>
    );
  return <>{children}</>;
}

function inline(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(INLINE)) {
    const at = m.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    const [whole, , code, label, href, bold, italic, url] = m;
    if (code !== undefined)
      out.push(
        <code key={at} className="break-words rounded bg-raised px-1 py-0.5 text-[0.85em]">
          {code.trim()}
        </code>,
      );
    else if (label !== undefined)
      out.push(
        <Anchor key={at} href={href ?? ""}>
          {inline(label)}
        </Anchor>,
      );
    else if (bold !== undefined) out.push(<strong key={at}>{inline(bold)}</strong>);
    else if (italic !== undefined) out.push(<em key={at}>{inline(italic)}</em>);
    else if (url !== undefined)
      out.push(
        <Anchor key={at} href={url}>
          {url}
        </Anchor>,
      );
    last = at + whole.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

const FENCE = /^\s*(```+|~~~+)/;
const ITEM = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
const HEADING = /^(#{1,6})\s+(.*)$/;
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;
const DIVIDER = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/;

const isTable = (lines: string[], i: number) =>
  (lines[i] ?? "").includes("|") && DIVIDER.test(lines[i + 1] ?? "");

const startsBlock = (lines: string[], i: number) => {
  const line = lines[i] ?? "";
  return [FENCE, ITEM, HEADING, RULE, /^\s*>/].some((r) => r.test(line)) || isTable(lines, i);
};

function cells(row: string): string[] {
  const trimmed = row.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split(/(?<!\\)\|/).map((c) => c.trim().replaceAll("\\|", "|"));
}

function TableBlock(props: { rows: string[][] }) {
  const [head = [], ...body] = props.rows;
  return (
    <div className="overflow-x-auto">
      <table className="border-collapse text-sm">
        <thead>
          <tr>
            {head.map((c, i) => (
              <th key={i} className="border border-line bg-raised px-2.5 py-1.5 text-left font-medium">
                {inline(c)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {body.map((row, r) => (
            <tr key={r}>
              {head.map((_, i) => (
                <td key={i} className="border border-line px-2.5 py-1.5 align-top">
                  {inline(row[i] ?? "")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function blocks(lines: string[]): ReactNode[] {
  const out: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const key = i;
    const line = lines[i] ?? "";
    const fence = FENCE.exec(line);
    const heading = HEADING.exec(line);
    const item = ITEM.exec(line);
    if (!line.trim()) {
      i++;
    } else if (fence) {
      const code: string[] = [];
      for (i++; i < lines.length && !(lines[i] ?? "").trim().startsWith(fence[1] ?? "```"); i++)
        code.push(lines[i] ?? "");
      i++;
      out.push(
        <pre key={key} className="overflow-x-auto rounded-lg border border-line bg-raised p-3 text-xs">
          <code>{code.join("\n")}</code>
        </pre>,
      );
    } else if (heading) {
      out.push(
        <p key={key} className={`font-semibold ${(heading[1] ?? "").length < 3 ? "text-base" : ""}`}>
          {inline(heading[2] ?? "")}
        </p>,
      );
      i++;
    } else if (RULE.test(line)) {
      out.push(<hr key={key} className="border-line" />);
      i++;
    } else if (isTable(lines, i)) {
      const rows = [cells(line)];
      for (i += 2; i < lines.length && (lines[i] ?? "").includes("|"); i++) rows.push(cells(lines[i] ?? ""));
      out.push(<TableBlock key={key} rows={rows} />);
    } else if (/^\s*>/.test(line)) {
      const quote: string[] = [];
      for (; i < lines.length && /^\s*>/.test(lines[i] ?? ""); i++)
        quote.push((lines[i] ?? "").replace(/^\s*> ?/, ""));
      out.push(
        <blockquote key={key} className="space-y-2 border-l-2 border-line pl-3 text-muted">
          {blocks(quote)}
        </blockquote>,
      );
    } else if (item) {
      const [node, next] = list(lines, i, item);
      out.push(<Fragment key={key}>{node}</Fragment>);
      i = next;
    } else {
      const text: string[] = [];
      do text.push(lines[i++] ?? "");
      while (i < lines.length && (lines[i] ?? "").trim() && !startsBlock(lines, i));
      out.push(
        <p key={key} className="whitespace-pre-wrap">
          {inline(text.join("\n"))}
        </p>,
      );
    }
  }
  return out;
}

const depthOf = (line: string) => line.length - line.trimStart().length;

/** Lista od wiersza `i`. Wiersze bardziej wcięte należą do pozycji (także lista w liście). */
function list(lines: string[], i: number, first: RegExpExecArray): [ReactNode, number] {
  const indent = (first[1] ?? "").length;
  const ordered = /\d/.test(first[2] ?? "");
  const entries: string[][] = [];
  while (i < lines.length) {
    const line = lines[i] ?? "";
    const item = ITEM.exec(line);
    const depth = depthOf(line);
    if (item && depth <= indent) {
      if (/\d/.test(item[2] ?? "") !== ordered || depth < indent) break;
      entries.push([item[3] ?? ""]);
    } else if (!line.trim()) {
      // pusty wiersz nie kończy listy, gdy dalej jest jej pozycja albo wcięta treść
      const next = lines[i + 1] ?? "";
      const belongs = ITEM.test(next) ? depthOf(next) >= indent : depthOf(next) > indent;
      if (!next.trim() || !belongs) break;
      entries.at(-1)?.push("");
    } else if (depth > indent) {
      entries.at(-1)?.push(line.slice(Math.min(depth, indent + 2)));
    } else break;
    i++;
  }
  const content = entries.map((e, n) => (
    <li key={n} className="space-y-1">
      {blocks(e)}
    </li>
  ));
  const node = ordered ? (
    <ol start={Number.parseInt(first[2] ?? "1", 10)} className="list-decimal space-y-1 pl-6">
      {content}
    </ol>
  ) : (
    <ul className="list-disc space-y-1 pl-5">{content}</ul>
  );
  return [node, i];
}

export function Markdown(props: { text: string }) {
  return (
    <div className="space-y-3 break-words">{blocks(props.text.replaceAll("\r\n", "\n").split("\n"))}</div>
  );
}
