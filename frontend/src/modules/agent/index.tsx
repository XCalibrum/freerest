/** Czat z agentem AI: rozmowy, pliki i odpowiedzi na żywo. */

import { useCallback, useEffect, useLayoutEffect, useRef, useState, type DragEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, apiMessage, apiUpload } from "../../shared/api";
import { t } from "../../shared/i18n";
import { Button, ErrorNote, Icon, IconButton, LinkButton, readOpen, saveOpen } from "../design_system";
import { Composer } from "./composer";
import { ConversationList } from "./conversations";
import {
  conversationUrl,
  useConversation,
  type AgentStatus,
  type Conversation,
  type ConversationRow,
} from "./data";
import { ChoiceButton, useModelOptions, type Choice } from "./model-choice";
import { AgentMessage, UserMessage } from "./messages-view";
import "./messages";

export { AgentSettingsCard } from "./settings-card";

const EXAMPLES = ["agent.example1", "agent.example2", "agent.example3"];
/** Tak blisko dołu uznajemy, że użytkownik śledzi odpowiedź. */
const NEAR_BOTTOM = 120;
/** Stan zwinięcia historii rozmów na szerokim ekranie. */
const HISTORY_KEY = "agent.history";

function TitleField(props: { value: string; onCommit: (title: string) => void }) {
  const [draft, setDraft] = useState(props.value);
  useEffect(() => setDraft(props.value), [props.value]);
  return (
    <input
      aria-label={t("agent.title")}
      value={draft}
      placeholder={t("agent.untitled")}
      onChange={(e) => setDraft(e.target.value)}
      onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
      onBlur={() => {
        const title = draft.trim();
        if (!title) setDraft(props.value);
        else if (title !== props.value) props.onCommit(title);
      }}
      className="min-w-0 flex-1 truncate rounded-md border border-transparent bg-transparent px-2 py-1 text-sm font-semibold hover:border-line focus:border-accent focus:outline-none"
    />
  );
}

function StatusNote(props: { status: AgentStatus | null }) {
  const { status } = props;
  if (!status || status.ready) return null;
  return (
    <ErrorNote
      label={status.engine ? status.problem : t("agent.off")}
      action={
        <LinkButton to="/ustawienia" icon="settings">
          {t("nav.settings")}
        </LinkButton>
      }
    />
  );
}

function Welcome(props: { onPick?: (text: string) => void }) {
  return (
    <div className="m-auto grid w-full max-w-xl justify-items-center gap-4 text-center">
      <Icon name="agent" className="h-9 w-9 text-accent" />
      <h2 className="text-base font-semibold">{t("agent.start")}</h2>
      {props.onPick && (
        <ul className="grid w-full gap-2">
          {EXAMPLES.map((key) => (
            <li key={key}>
              <button
                type="button"
                onClick={() => props.onPick?.(t(key))}
                className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-left text-sm text-muted transition-colors hover:bg-raised hover:text-ink"
              >
                {t(key)}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function AgentPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [rows, setRows] = useState<ConversationRow[] | null>(null);
  const [status, setStatus] = useState<AgentStatus | null>(null);
  const [text, setText] = useState("");
  const [picked, setPicked] = useState<Choice | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [listOpen, setListOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(() => readOpen(HISTORY_KEY, true));
  const [dragging, setDragging] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const follow = useRef(true);
  const keepDraft = useRef(false);

  const loadRows = useCallback(() => {
    api<ConversationRow[]>("/api/agent/conversations")
      .then(setRows)
      .catch((e: unknown) => setProblem(apiMessage(e)));
  }, []);
  const { data, setData, live, error, reload } = useConversation(id, loadRows);

  const options = useModelOptions();
  // wybór rozmowy obowiązuje, dopóki w Ustawieniach jest ten sam silnik
  const saved = data && options && data.engine === options.engine ? data : null;
  const choice: Choice = picked ?? { model: saved?.model ?? "", effort: saved?.effort ?? "" };

  useEffect(() => {
    loadRows();
    api<AgentStatus>("/api/agent/status")
      .then(setStatus)
      .catch(() => setStatus(null));
  }, [loadRows]);
  useEffect(() => {
    // rozmowa założona przy pierwszym pliku: niewysłany tekst zostaje
    if (!keepDraft.current) {
      setText("");
      setProblem("");
      setPicked(null);
    }
    keepDraft.current = false;
    follow.current = true;
    setListOpen(false);
  }, [id]);
  useLayoutEffect(() => {
    const el = scroller.current;
    if (el && follow.current) el.scrollTop = el.scrollHeight;
  }, [data, live]);

  /** Czynność na rozmowie: jedna naraz, błąd pokazany nad polem wiadomości. */
  const act = async (work: () => Promise<void>) => {
    if (busy) return;
    setBusy(true);
    setProblem("");
    try {
      await work();
    } catch (e) {
      setProblem(apiMessage(e));
    } finally {
      setBusy(false);
    }
  };
  /** Rozmowa powstaje dopiero z pierwszą wiadomością albo plikiem, więc nie ma pustych na liście. */
  const ensure = async (): Promise<string> => {
    if (id) return id;
    const made = await api<Conversation>("/api/agent/conversations", { method: "POST" });
    keepDraft.current = true;
    navigate(`/agent/${made.id}`, { replace: true });
    return made.id;
  };
  const send = () =>
    act(async () => {
      const target = await ensure();
      const sent = await api<Conversation>(`${conversationUrl(target)}/messages`, {
        method: "POST",
        // bez znanych opcji zostaje poprzedni wybór rozmowy
        json: options ? { text, ...choice } : { text },
      });
      follow.current = true;
      setText("");
      setPicked(null);
      setData(sent);
      loadRows();
    });
  const attach = (files: File[]) =>
    act(async () => {
      const target = await ensure();
      const url = `${conversationUrl(target)}/attachments`;
      try {
        for (const file of files) await apiUpload(`${url}?name=${encodeURIComponent(file.name)}`, file);
      } finally {
        setData(await api<Conversation>(conversationUrl(target)));
        loadRows();
      }
    });
  const detach = (name: string) =>
    act(async () => {
      if (!id) return;
      await api(`${conversationUrl(id)}/attachments/${encodeURIComponent(name)}`, { method: "DELETE" });
      await reload();
    });
  const stop = () =>
    act(async () => {
      if (id) setData(await api<Conversation>(`${conversationUrl(id)}/stop`, { method: "POST" }));
      loadRows();
    });
  const rename = (title: string) =>
    act(async () => {
      if (id)
        setData(await api<Conversation>(conversationUrl(id), { method: "PATCH", json: { title } }));
      loadRows();
    });
  const remove = (doomed: string) =>
    act(async () => {
      await api(conversationUrl(doomed), { method: "DELETE" });
      if (doomed === id) navigate("/agent");
      loadRows();
    });

  const toggleHistory = () => {
    saveOpen(HISTORY_KEY, !historyOpen);
    setHistoryOpen(!historyOpen);
  };

  const off = status !== null && status.engine === "";
  const canDrop = (e: DragEvent) => !off && e.dataTransfer.types.includes("Files");
  const messages = data?.messages ?? [];
  const list = <ConversationList rows={rows} onDelete={(x) => void remove(x)} />;

  return (
    <div className="flex h-full">
      <section
        className="relative flex min-w-0 flex-1 flex-col"
        onDragOver={(e) => {
          if (!canDrop(e)) return;
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
        }}
        onDrop={(e) => {
          setDragging(false);
          if (!canDrop(e)) return;
          e.preventDefault();
          void attach(Array.from(e.dataTransfer.files));
        }}
      >
        <header className="flex h-12 shrink-0 items-center gap-1 border-b border-line px-3">
          {data ? (
            <TitleField value={data.title} onCommit={(x) => void rename(x)} />
          ) : (
            <h1 className="min-w-0 flex-1 px-2 text-sm font-semibold">{t("nav.agent")}</h1>
          )}
          {!historyOpen && (
            <span className="hidden items-center gap-1 lg:flex">
              <IconButton icon="plus" label={t("agent.new")} onClick={() => navigate("/agent")} />
              <Button variant="secondary" icon="collapse" ariaLabel={t("agent.historyShow")} onClick={toggleHistory}>
                {t("agent.list")}
              </Button>
            </span>
          )}
          <span className="lg:hidden">
            <IconButton icon="chat" label={t("agent.list")} onClick={() => setListOpen(!listOpen)} />
          </span>
        </header>
        {listOpen && (
          <div className="absolute bottom-0 right-0 top-12 z-20 w-72 max-w-[85%] border-l border-line bg-surface shadow-xl lg:hidden">
            {list}
          </div>
        )}
        <div
          ref={scroller}
          onScroll={(e) => {
            const el = e.currentTarget;
            follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM;
          }}
          className="min-h-0 flex-1 overflow-y-auto px-4"
        >
          <div className="mx-auto flex min-h-full max-w-3xl flex-col gap-6 py-6">
            {error && <ErrorNote label={error} onRetry={() => void reload()} />}
            {!error && messages.length === 0 && (!id || data) && (
              <Welcome onPick={off ? undefined : setText} />
            )}
            {messages.map((m) =>
              m.role === "user" ? (
                <UserMessage key={m.id} message={m} />
              ) : (
                <AgentMessage key={m.id} message={m} live={m.status === "running" ? live : undefined} />
              ),
            )}
          </div>
        </div>
        <div className="shrink-0 px-4 pb-4">
          <div className="mx-auto grid max-w-3xl gap-2">
            <StatusNote status={status} />
            {problem && <p className="text-sm text-danger">{problem}</p>}
            <Composer
              text={text}
              onText={setText}
              files={data?.pending ?? []}
              onFiles={(f) => void attach(f)}
              onRemoveFile={(name) => void detach(name)}
              onSend={() => void send()}
              onStop={() => void stop()}
              running={data?.running ?? false}
              busy={busy}
              disabled={off || Boolean(error)}
            >
              {options?.engine && (
                <ChoiceButton options={options} value={choice} onChange={setPicked} disabled={busy} />
              )}
            </Composer>
          </div>
        </div>
        {dragging && (
          <div className="pointer-events-none absolute inset-2 z-30 flex items-center justify-center rounded-xl border-2 border-dashed border-accent bg-surface/90 text-sm font-medium">
            {t("agent.drop")}
          </div>
        )}
      </section>
      {historyOpen && (
        <aside className="hidden w-60 shrink-0 flex-col border-l border-line bg-surface lg:flex">
          <header className="flex h-12 shrink-0 items-center gap-1 border-b border-line px-2">
            <IconButton icon="expand" label={t("agent.historyHide")} onClick={toggleHistory} />
            <h2 className="min-w-0 flex-1 truncate text-sm font-semibold">{t("agent.list")}</h2>
          </header>
          <div className="min-h-0 flex-1">{list}</div>
        </aside>
      )}
    </div>
  );
}
