/** Kafelek: klikalna treść obok akcji, odcień kanału/foldera (pasek albo całe tło), przeciąganie. */

import { ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { cn } from "../../shared/cn";
import { Badge, Icon, Pencil, type IconName, type TintColor } from "./controls";

/** Lewy pasek kafelka w odcieniu foldera albo kanału. */
const TILE_BAR: Record<"neutral" | TintColor, string> = {
  neutral: "border-l-line",
  blue: "border-l-accent",
  green: "border-l-tint-green",
  amber: "border-l-tint-amber",
  violet: "border-l-tint-violet",
  rose: "border-l-tint-rose",
};

/** Tło całego kafelka (foldery): pełne klasy, żeby Tailwind je wygenerował. */
export const TILE_FILL: Record<TintColor, string> = {
  blue: "bg-fill-blue",
  green: "bg-fill-green",
  amber: "bg-fill-amber",
  violet: "bg-fill-violet",
  rose: "bg-fill-rose",
};

const TILE_ICON: Record<"neutral" | TintColor, string> = {
  neutral: "text-muted",
  blue: "text-accent",
  green: "text-tint-green",
  amber: "text-tint-amber",
  violet: "text-tint-violet",
  rose: "text-tint-rose",
};

/** Kafelek o stałych wymiarach: klikalna treść obok kolumny akcji.
 * Może być ciągnięty (draggable + onItemDragStart) i przyjęty jako cel upuszczenia (onItemDrop). */
export function Tile(props: {
  title: string;
  subtitle?: string;
  badge?: string;
  tone?: "neutral" | TintColor;
  /** Kolor jako tło całego kafelka (foldery), a nie tylko lewy pasek. */
  filled?: boolean;
  icon?: IconName;
  /** Dodatkowa linia pod opisem (np. podsumowanie kanałów systemu). */
  meta?: ReactNode;
  to?: string;
  onClick?: () => void;
  actions?: ReactNode;
  draggable?: boolean;
  onItemDragStart?: () => void;
  onItemDragEnd?: () => void;
  onItemDrop?: () => void;
}) {
  const tone = props.tone ?? "neutral";
  const [over, setOver] = useState(false);
  const body = (
    <div className="flex min-w-0 flex-1 flex-col gap-1">
      <div className="flex items-start justify-between gap-2">
        <span className="flex min-w-0 flex-1 items-center gap-2">
          {props.icon && <Icon name={props.icon} className={cn("h-4 w-4", TILE_ICON[tone])} />}
          <span className="truncate font-medium">{props.title}</span>
          {props.to && <Pencil />}
        </span>
        {props.badge && <Badge tone={tone === "neutral" ? "neutral" : tone}>{props.badge}</Badge>}
      </div>
      {props.subtitle && <span className="line-clamp-3 text-sm text-muted">{props.subtitle}</span>}
      {props.meta && <div className="mt-auto flex flex-wrap gap-1 pt-1">{props.meta}</div>}
    </div>
  );
  const clickable = props.to ? (
    <Link
      to={props.to}
      className="flex min-h-24 flex-1 flex-col rounded-lg p-1 text-left transition-colors group-hover:text-ink"
    >
      {body}
    </Link>
  ) : props.onClick ? (
    <button
      type="button"
      onClick={props.onClick}
      className="flex min-h-24 flex-1 flex-col rounded-lg p-1 text-left"
    >
      {body}
    </button>
  ) : (
    <div className="flex min-h-24 flex-1 flex-col p-1">{body}</div>
  );
  return (
    <li
      className={cn("flex h-full rounded-xl", over && "ring-2 ring-accent")}
      draggable={props.draggable}
      onDragStart={(e) => {
        if (e.dataTransfer) {
          e.dataTransfer.setData("text/plain", props.title);
          e.dataTransfer.effectAllowed = "move";
        }
        props.onItemDragStart?.();
      }}
      onDragEnd={() => {
        setOver(false);
        props.onItemDragEnd?.();
      }}
      onDragOver={
        props.onItemDrop
          ? (e) => {
              e.preventDefault();
              if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
              setOver(true);
            }
          : undefined
      }
      onDragLeave={() => setOver(false)}
      onDrop={
        props.onItemDrop
          ? (e) => {
              e.preventDefault();
              setOver(false);
              props.onItemDrop?.();
            }
          : undefined
      }
    >
      <div
        className={cn(
          "group flex h-full w-full items-stretch gap-2 rounded-xl border border-line border-l-4 p-3 shadow-card transition-colors hover:border-accent/60 hover:shadow-glow",
          props.filled && tone !== "neutral" ? TILE_FILL[tone] : "bg-surface",
          TILE_BAR[tone],
        )}
      >
        {clickable}
        {props.actions && <div className="flex shrink-0 flex-col items-end gap-1">{props.actions}</div>}
      </div>
    </li>
  );
}
