/** Pole wiadomości: tekst, załączniki, wysłanie albo zatrzymanie odpowiedzi. */

import { useEffect, useRef, type ClipboardEvent, type KeyboardEvent, type ReactNode } from "react";
import { t } from "../../shared/i18n";
import { Button, IconButton } from "../design_system";
import type { Attachment } from "./data";
import { FileChip } from "./messages-view";
import "./messages";

const MAX_HEIGHT = 240;

export function Composer(props: {
  text: string;
  onText: (text: string) => void;
  files: Attachment[];
  onFiles: (files: File[]) => void;
  onRemoveFile: (name: string) => void;
  onSend: () => void;
  onStop: () => void;
  running: boolean;
  busy: boolean;
  disabled: boolean;
  /** Wybór modelu obok spinacza. */
  children?: ReactNode;
}) {
  const area = useRef<HTMLTextAreaElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const filled = Boolean(props.text.trim()) || props.files.length > 0;
  const ready = filled && !props.disabled && !props.busy && !props.running;

  // pole rośnie z treścią do kilkunastu wierszy
  useEffect(() => {
    const el = area.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${String(Math.min(el.scrollHeight, MAX_HEIGHT))}px`;
  }, [props.text]);

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
    e.preventDefault();
    if (ready) props.onSend();
  };
  const onPaste = (e: ClipboardEvent) => {
    const files = Array.from(e.clipboardData.files);
    if (!files.length) return;
    e.preventDefault();
    props.onFiles(files);
  };

  return (
    <div className="rounded-2xl border border-field bg-surface p-2 shadow-card focus-within:border-accent">
      {props.files.length > 0 && (
        <div className="flex flex-wrap gap-1.5 px-1 pb-2 pt-1">
          {props.files.map((f) => (
            <FileChip key={f.name} file={f} onRemove={() => props.onRemoveFile(f.name)} />
          ))}
        </div>
      )}
      <textarea
        ref={area}
        rows={1}
        aria-label={t("agent.message")}
        placeholder={t("agent.placeholder")}
        value={props.text}
        disabled={props.disabled}
        onChange={(e) => props.onText(e.target.value)}
        onKeyDown={onKey}
        onPaste={onPaste}
        className="block w-full resize-none bg-transparent px-2 py-1.5 text-sm text-ink outline-none placeholder:text-muted disabled:cursor-not-allowed"
      />
      <div className="flex items-center justify-between gap-2 pt-1">
        <div className="flex min-w-0 items-center gap-1">
          <IconButton
            icon="attach"
            label={t("agent.attach")}
            disabled={props.disabled || props.busy}
            onClick={() => picker.current?.click()}
          />
          {props.children}
        </div>
        <input
          ref={picker}
          type="file"
          multiple
          hidden
          data-testid="agent-files"
          onChange={(e) => {
            const files = Array.from(e.target.files ?? []);
            e.target.value = ""; // ten sam plik można dodać ponownie
            if (files.length) props.onFiles(files);
          }}
        />
        {props.running ? (
          <Button icon="stop" onClick={props.onStop} disabled={props.busy}>
            {t("agent.stop")}
          </Button>
        ) : (
          <Button icon="send" variant="primary" onClick={props.onSend} disabled={!ready}>
            {t("agent.send")}
          </Button>
        )}
      </div>
    </div>
  );
}
