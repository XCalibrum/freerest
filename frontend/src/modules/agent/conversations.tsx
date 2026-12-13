/** Lista rozmów z agentem: nowa, wybór i usunięcie. */

import { useState } from "react";
import { NavLink } from "react-router-dom";
import { cn } from "../../shared/cn";
import { t } from "../../shared/i18n";
import { ConfirmDialog, IconButton, LinkButton } from "../design_system";
import type { ConversationRow } from "./data";
import "./messages";

export function ConversationList(props: {
  rows: ConversationRow[] | null;
  onDelete: (id: string) => void;
}) {
  const [doomed, setDoomed] = useState<ConversationRow | null>(null);
  const nameOf = (row: ConversationRow) => row.title || t("agent.untitled");
  return (
    <div className="flex h-full min-h-0 flex-col gap-2 p-2">
      <LinkButton to="/agent" icon="plus">
        {t("agent.new")}
      </LinkButton>
      <nav aria-label={t("agent.list")} className="min-h-0 flex-1 overflow-y-auto">
        {props.rows?.length === 0 && (
          <p className="px-2 py-3 text-xs text-muted">{t("agent.noConversations")}</p>
        )}
        <ul className="space-y-0.5">
          {props.rows?.map((row) => (
            <li key={row.id} className="flex items-center gap-0.5">
              <NavLink
                to={`/agent/${row.id}`}
                className={({ isActive }) =>
                  cn(
                    "flex min-w-0 flex-1 items-center gap-2 rounded-lg px-2.5 py-2 text-sm transition-colors",
                    isActive ? "bg-raised text-ink" : "text-muted hover:bg-raised hover:text-ink",
                  )
                }
              >
                {row.running && (
                  <span
                    title={t("agent.working")}
                    className="h-2 w-2 shrink-0 animate-pulse rounded-full bg-accent"
                  />
                )}
                <span className="truncate">{nameOf(row)}</span>
              </NavLink>
              <IconButton
                icon="trash"
                label={`${t("agent.delete")}: ${nameOf(row)}`}
                onClick={() => setDoomed(row)}
              />
            </li>
          ))}
        </ul>
      </nav>
      {doomed && (
        <ConfirmDialog
          title={`${t("agent.delete")}: ${nameOf(doomed)}`}
          message={t("agent.deleteInfo")}
          onCancel={() => setDoomed(null)}
          onConfirm={() => {
            setDoomed(null);
            props.onDelete(doomed.id);
          }}
        />
      )}
    </div>
  );
}
