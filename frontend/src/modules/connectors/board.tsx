/** Tablica łącznika: „Wystawiasz” (B) po lewej, „System docelowy” (C) po prawej, usługi z operacjami
 * i linie połączeń. Połączenie tworzy przeciągnięcie uchwytu operacji B na operację C albo klik-klik. */

import { useRef, useState } from "react";
import { Link as RouterLink, useNavigate } from "react-router-dom";
import { t } from "../../shared/i18n";
import { Badge, Button, Card, ErrorNote, IconButton, Lines, TextField, type Link } from "../design_system";
import { ConfigFields } from "./config-card";
import { DropTarget } from "./drop-target";
import { TargetSystems } from "./target-systems";
import {
  findOp,
  KIND_LABEL,
  KINDS,
  newOperation,
  newService,
  opLabel,
  SERVICE_FIELDS,
  type ChannelKind,
  type Connector,
  type Operation,
  type Route,
  type Service,
  type Side,
} from "./types";
import "./messages";

export type Save = (side: Side, services: Service[]) => Promise<string>;

export type Linking = {
  picked: string | null;
  /** źródło łączenia w toku: przeciągane albo wybrane kliknięciem */
  pending: string | null;
  onPick: (opId: string | null) => void;
  onDrag: (opId: string | null) => void;
  onConnect: (targetOp: string) => void;
};

export function ServiceBox(props: Linking & {
  conn: Connector;
  side: Side;
  service: Service;
  services: Service[];
  onSave: Save;
}) {
  const { service, side } = props;
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const replace = async (next: Service | null) => {
    const list = props.services.flatMap((s) => (s.id === service.id ? (next ? [next] : []) : [s]));
    setError(await props.onSave(side, list));
  };
  const addOperation = () =>
    void replace({ ...service, operations: [...service.operations, newOperation(side, service.kind, service.operations.length + 1) as Operation] });
  return (
    <section aria-label={`${t("conn.service")} ${service.name}`} className="rounded-xl border border-line bg-surface">
      <header className="flex items-center gap-2 border-b border-line px-3 py-2">
        <Badge tone="blue">{KIND_LABEL[service.kind]}</Badge>
        <span className="min-w-0 flex-1 truncate text-sm font-medium">{service.name}</span>
        <IconButton label={`${t("conn.serviceSettings")} ${service.name}`} icon="settings" onClick={() => setOpen(!open)} />
      </header>
      {open && (
        <div className="grid gap-3 border-b border-line p-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <TextField label={t("conn.serviceName")} value={service.name} onCommit={(name) => void replace({ ...service, name })} />
            <TextField label={t("conn.serviceSlug")} value={service.slug} onCommit={(slug) => void replace({ ...service, slug })} />
          </div>
          <ConfigFields cfg={service} fields={SERVICE_FIELDS[side][service.kind]} onSave={(s) => void replace(s)} onBadJson={() => setError(t("conn.badJson"))} />
          <div>
            <Button variant="danger" icon="trash" onClick={() => void replace(null)}>
              {t("conn.removeService")}
            </Button>
          </div>
        </div>
      )}
      {error && (
        <div className="p-3">
          <ErrorNote label={error} />
        </div>
      )}
      <ul className="divide-y divide-line text-sm">
        {service.operations.map((op) => (
          <OperationRow key={op.id} {...props} op={op} />
        ))}
      </ul>
      <div className="p-2">
        <Button variant="ghost" icon="plus" onClick={addOperation}>
          {t("conn.addOperation")}
        </Button>
      </div>
    </section>
  );
}

function OperationRow(props: Linking & {
  conn: Connector;
  side: Side;
  service: Service;
  op: Operation;
}) {
  const { conn, side, op } = props;
  const [grabbing, setGrabbing] = useState(false);
  const exposed = side === "exposed";
  const route = exposed ? conn.routes.find((r) => r.exposed_op === op.id) : undefined;
  const linked = route ? findOp(conn.target.services, route.target_op) : null;
  const incoming = exposed ? 0 : conn.routes.filter((r) => r.target_op === op.id).length;
  const label = opLabel(props.service.kind, op);
  const handle = (
    <button
      type="button"
      draggable
      aria-label={`${t("conn.connectFrom")} ${op.name}`}
      aria-pressed={props.picked === op.id}
      title={t("conn.dragHint")}
      onClick={() => props.onPick(props.picked === op.id ? null : op.id)}
      onDragStart={(e) => {
        e.dataTransfer?.setData("text/plain", op.id);
        props.onDrag(op.id);
        setGrabbing(true);
      }}
      onDragEnd={() => {
        props.onDrag(null);
        setGrabbing(false);
      }}
      className={`h-4 w-4 shrink-0 cursor-grab rounded-full border-2 transition-all ${
        grabbing
          ? "scale-125 border-accent bg-accent ring-4 ring-accent/30"
          : props.picked === op.id
            ? "border-accent bg-accent ring-2 ring-accent/40"
            : "border-accent bg-surface hover:scale-110 hover:ring-2 hover:ring-accent/40"
      }`}
    />
  );
  const className = "flex items-center gap-2 px-3 py-2";
  const content = (
    <>
      {!exposed && <span className="h-3 w-3 shrink-0 rounded-full border-2 border-line" aria-hidden="true" />}
      <div className="min-w-0 flex-1">
        <RouterLink to={`/lacznik/${conn.slug}/operacja/${op.id}`} className="block truncate font-medium hover:underline">
          {op.name}
        </RouterLink>
        <span className="block truncate font-mono text-xs text-muted">{label !== op.name ? label : ""}</span>
        {op.description && (
          <span title={op.description} className="line-clamp-2 text-xs text-muted">
            {op.description}
          </span>
        )}
        {linked && <span className="block truncate text-xs text-muted md:hidden">→ {linked.op.name}</span>}
      </div>
      {exposed &&
        (route ? (
          <RouterLink to={`/lacznik/${conn.slug}/polaczenie/${op.id}`} className="text-xs text-accent hover:underline">
            {t("conn.openRoute")}
          </RouterLink>
        ) : (
          <Badge tone="amber">{t("conn.unrouted")}</Badge>
        ))}
      {!exposed && incoming > 0 && <Badge>{String(incoming)}</Badge>}
      {!exposed && props.picked && (
        <Button variant="secondary" ariaLabel={`${t("conn.connectTo")} ${op.name}`} onClick={() => props.onConnect(op.id)}>
          {t("conn.connectHere")}
        </Button>
      )}
      {exposed && handle}
    </>
  );
  if (exposed)
    return (
      <li data-field={`source:${op.id}`} className={`${className} ${props.pending === op.id ? "bg-accent/10" : ""}`}>
        {content}
      </li>
    );
  return (
    <DropTarget field={`target:${op.id}`} pending={props.pending !== null} onDrop={() => props.onConnect(op.id)} className={className}>
      {content}
    </DropTarget>
  );
}

export function AddService(props: { side: Side; services: Service[]; onSave: Save; system?: string }) {
  const [error, setError] = useState("");
  const add = async (kind: ChannelKind) => {
    const n = props.services.length + 1;
    const service = { ...newService(props.side, kind, n), ...(props.system ? { system: props.system } : {}) } as Service;
    setError(await props.onSave(props.side, [...props.services, service]));
  };
  return (
    <div className="grid gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium uppercase tracking-wide text-muted">{t("conn.addService")}</span>
        {KINDS.map((k) => (
          <Button key={k} variant="secondary" icon="plus" ariaLabel={`${t("conn.addService")} ${KIND_LABEL[k]}`} onClick={() => void add(k)}>
            {KIND_LABEL[k]}
          </Button>
        ))}
      </div>
      {error && <ErrorNote label={error} />}
    </div>
  );
}

export function Board(props: {
  conn: Connector;
  onSave: Save;
  onRoutes: (routes: Route[]) => Promise<string>;
  onPatch: (body: Record<string, unknown>) => Promise<string>;
}) {
  const { conn } = props;
  const navigate = useNavigate();
  const box = useRef<HTMLDivElement>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [dragged, setDragged] = useState<string | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const [error, setError] = useState("");
  const connect = async (targetOp: string) => {
    const source = dragged ?? picked;
    setPicked(null);
    setDragged(null);
    if (!source) return;
    const old = conn.routes.find((r) => r.exposed_op === source);
    if (old?.target_op === targetOp) return;
    const route: Route = { exposed_op: source, target_op: targetOp, request_mapping: [], response_mapping: [], errors: [] };
    setError(await props.onRoutes([...conn.routes.filter((r) => r.exposed_op !== source), route]));
  };
  const links: Link[] = conn.routes.map((r, i) => ({ key: `${r.exposed_op}-${r.target_op}`, source: r.exposed_op, target: r.target_op, index: i }));
  const linking: Linking = { picked, pending: dragged ?? picked, onPick: setPicked, onDrag: setDragged, onConnect: (id) => void connect(id) };
  const exposed = conn.exposed.services;
  return (
    <Card title={t("conn.board")} subtitle={t("conn.board.hint")} count={conn.routes.length} collapsible storageKey={`conn.board.${conn.slug}`}>
      <div className="grid gap-3">
        {error && <ErrorNote label={error} />}
        {picked && <p className="text-sm text-muted">{t("conn.pickHint")}</p>}
        <div ref={box} className="relative grid gap-6 md:grid-cols-2 md:gap-x-24">
          <div className="grid content-start gap-3">
            <div>
              <h2 className="text-base font-semibold">{t("conn.side.exposed")}</h2>
              <p className="text-xs text-muted">{t("conn.side.exposed.hint")}</p>
            </div>
            {exposed.map((s) => (
              <ServiceBox key={s.id} {...linking} conn={conn} side="exposed" service={s} services={exposed} onSave={props.onSave} />
            ))}
            <AddService side="exposed" services={exposed} onSave={props.onSave} />
          </div>
          <TargetSystems conn={conn} linking={linking} onSave={props.onSave} onPatch={props.onPatch} />
          <Lines
            container={box}
            links={links}
            active={hover}
            onHover={setHover}
            onClick={(i) => {
              const r = conn.routes[i];
              if (r) navigate(`/lacznik/${conn.slug}/polaczenie/${r.exposed_op}`);
            }}
            from="md"
            pending={linking.pending}
          />
        </div>
      </div>
    </Card>
  );
}
