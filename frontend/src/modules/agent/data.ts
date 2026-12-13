/** Dane czatu: typy API i rozmowa z podglądem odpowiedzi na żywo (SSE). */

import { useCallback, useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";

export type TextBlock = { type: "text"; text: string };
export type ToolBlock = {
  type: "tool";
  id: string;
  name: string;
  input: Record<string, unknown>;
  /** null = jeszcze trwa */
  ok: boolean | null;
  result: string;
};
export type Block = TextBlock | ToolBlock;
export type Attachment = { name: string; size: number };
export type Message = {
  id: string;
  role: "user" | "assistant";
  text: string;
  attachments: Attachment[];
  blocks: Block[];
  status: "running" | "done" | "failed" | "cancelled";
  error: string;
};
export type ConversationRow = { id: string; title: string; updated_at: string; running: boolean };
export type Conversation = ConversationRow & {
  pending: Attachment[];
  messages: Message[];
  /** Wybór z ostatniej wiadomości. Obowiązuje tylko dla silnika `engine`. */
  engine: string;
  model: string;
  effort: string;
};
export type AgentStatus = { engine: string; ready: boolean; version: string; problem: string };

/** Odpowiedź w toku: skończone bloki i tekst, który właśnie powstaje. */
export type Live = { blocks: Block[]; partial: string; thinking?: boolean };

export const conversationUrl = (id: string) => `/api/agent/conversations/${encodeURIComponent(id)}`;

const EMPTY: Live = { blocks: [], partial: "" };

export function useConversation(id: string | undefined, onChange: () => void) {
  const [data, setData] = useState<Conversation | null>(null);
  const [live, setLive] = useState<Live>(EMPTY);
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    if (!id) return;
    try {
      setData(await api<Conversation>(conversationUrl(id)));
      setError("");
    } catch (e) {
      setError(apiMessage(e));
    }
  }, [id]);

  useEffect(() => {
    setError("");
    if (!id) setData(null);
    else void reload();
  }, [id, reload]);

  // odpowiedź na poprzednią rozmowę nie może pokazać się w nowo wybranej
  const current = data && data.id === id ? data : null;
  const running = current?.running ?? false;

  useEffect(() => {
    if (!id || !running) return;
    setLive(EMPTY);
    const source = new EventSource(`${conversationUrl(id)}/stream`);
    const on = <T,>(kind: string, apply: (data: T) => void) =>
      source.addEventListener(kind, (e) => apply(JSON.parse((e as MessageEvent<string>).data) as T));
    on<Live>("snapshot", (d) => setLive({ blocks: d.blocks, partial: d.partial, thinking: d.thinking }));
    on("thinking", () => setLive((l) => ({ ...l, thinking: true })));
    on<{ text: string }>("delta", (d) =>
      setLive((l) => ({ ...l, partial: l.partial + d.text, thinking: false })),
    );
    on<{ index: number; block: Block }>("block", (d) =>
      setLive((l) => {
        const blocks = [...l.blocks];
        blocks[d.index] = d.block;
        return { blocks, partial: d.block.type === "text" ? "" : l.partial };
      }),
    );
    on("done", () => {
      source.close();
      void reload().then(onChange);
    });
    return () => source.close();
  }, [id, running, reload, onChange]);

  return { data: current, setData, live, error, reload };
}
