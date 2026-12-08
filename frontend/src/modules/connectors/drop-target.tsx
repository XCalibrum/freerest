/** Wiersz, na który można upuścić linię: podświetla się pod kursorem w trakcie łączenia. */

import { ReactNode, useState } from "react";

const OVER = "bg-accent/15 ring-2 ring-inset ring-accent";
/** w trakcie łączenia każdy cel dostaje widoczne obramowanie, żeby łatwo go znaleźć */
const WAITING = "bg-accent/10 ring-1 ring-inset ring-accent/40 transition-colors hover:bg-accent/15 hover:ring-2 hover:ring-inset hover:ring-accent";

export function DropTarget(props: {
  field: string;
  /** łączenie w toku (przeciąganie albo wybrane źródło) */
  pending: boolean;
  onDrop: (data: string) => void;
  className: string;
  children: ReactNode;
}) {
  const [over, setOver] = useState(false);
  const active = over && props.pending;
  return (
    <li
      data-field={props.field}
      data-over={active ? "true" : undefined}
      className={`${props.className} ${active ? OVER : props.pending ? WAITING : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={(e) => {
        if (!(e.relatedTarget instanceof Node && e.currentTarget.contains(e.relatedTarget))) setOver(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        props.onDrop(e.dataTransfer?.getData("text/plain") ?? "");
      }}
    >
      {props.children}
    </li>
  );
}
