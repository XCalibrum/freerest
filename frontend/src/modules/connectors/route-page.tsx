/** Połączenie operacji B z operacją C `/lacznik/:slug/polaczenie/:opId`: mapowanie żądania i odpowiedzi,
 * mapowanie błędów C → błędy B (linie jak na tablicy), tester i przebiegi tej operacji. */

import { useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { t } from "../../shared/i18n";
import { Badge, Button, Card, ErrorNote, IconButton, LinkButton, Lines, Page, TextField, type Link } from "../design_system";
import { useConnector } from "./data";
import { DropTarget } from "./drop-target";
import { MappingCard } from "./mapping-card";
import { RunsCard, TesterCard } from "./tester-card";
import { findOp, TECHNICAL, type Connector, type ErrorDef, type ErrorLink, type Route } from "./types";
import "./messages";

type Source = { id: string; name: string; detail: string };

function ErrorsBoard(props: {
  conn: Connector;
  route: Route;
  sources: Source[];
  targets: ErrorDef[];
  onSave: (errors: ErrorLink[]) => void;
}) {
  const { route } = props;
  const box = useRef<HTMLDivElement>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [dragged, setDragged] = useState<string | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const pending = dragged ?? picked;
  const connect = (source: string, target: string) => {
    setPicked(null);
    setDragged(null);
    const rest = route.errors.filter((e) => e.source !== source);
    props.onSave([...rest, { source, target, mapping: [] }]);
  };
  const links: Link[] = route.errors.flatMap((e, i) => (e.target ? [{ key: `${e.source}-${e.target}`, source: e.source, target: e.target, index: i }] : []));
  const sourceName = (id: string) => props.sources.find((s) => s.id === id)?.name ?? id;
  const targetName = (id: string) => props.targets.find((e) => e.id === id)?.name ?? t("conn.defaultError");
  const base = `/lacznik/${props.conn.slug}/polaczenie/${route.exposed_op}/mapowanie/blad`;
  return (
    <Card title={t("conn.errorsMap")} subtitle={t("conn.errorsMap.hint")} tone="amber" collapsible storageKey="conn.route.errors">
      <div className="grid gap-4">
        {picked && <p className="text-sm text-muted">{t("conn.pickErrorHint")}</p>}
        <div ref={box} className="relative grid gap-6 md:grid-cols-2 md:gap-x-24">
          <ul aria-label={t("conn.errorsC")} className="grid content-start gap-2">
            <li className="text-xs font-medium uppercase tracking-wide text-muted">{t("conn.errorsC")}</li>
            {props.sources.map((s) => (
              <li key={s.id} data-field={`source:${s.id}`} className="flex items-center gap-2 rounded-lg border border-line px-3 py-2 text-sm">
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{s.name}</span>
                  <span className="block truncate font-mono text-xs text-muted">{s.detail}</span>
                </span>
                <button
                  type="button"
                  draggable
                  aria-label={`${t("conn.connectFrom")} ${s.name}`}
                  aria-pressed={picked === s.id}
                  onClick={() => setPicked(picked === s.id ? null : s.id)}
                  onDragStart={(e) => {
                    e.dataTransfer?.setData("text/plain", s.id);
                    setDragged(s.id);
                  }}
                  onDragEnd={() => setDragged(null)}
                  className={`h-4 w-4 shrink-0 cursor-grab rounded-full border-2 border-accent ${picked === s.id ? "bg-accent" : "bg-surface"}`}
                />
              </li>
            ))}
          </ul>
          <ul aria-label={t("conn.errorsB")} className="grid content-start gap-2">
            <li className="text-xs font-medium uppercase tracking-wide text-muted">{t("conn.errorsB")}</li>
            {props.targets.length === 0 && <li className="text-sm text-muted">{t("conn.noErrorsB")}</li>}
            {props.targets.map((e) => (
              <DropTarget
                key={e.id}
                field={`target:${e.id}`}
                pending={pending !== null}
                onDrop={(data) => {
                  const source = data || pending;
                  if (source) connect(source, e.id);
                }}
                className="flex items-center gap-2 rounded-lg border border-line px-3 py-2 text-sm"
              >
                <span className="h-3 w-3 shrink-0 rounded-full border-2 border-line" aria-hidden="true" />
                <span className="min-w-0 flex-1 truncate font-medium">{e.name}</span>
                <Badge>{e.status}</Badge>
                {picked && (
                  <Button variant="secondary" ariaLabel={`${t("conn.connectTo")} ${e.name}`} onClick={() => connect(picked, e.id)}>
                    {t("conn.connectHere")}
                  </Button>
                )}
              </DropTarget>
            ))}
          </ul>
          <Lines container={box} links={links} active={hover} onHover={setHover} from="md" pending={pending} />
        </div>
        {route.errors.length > 0 && (
          <ul aria-label={t("conn.errorLinks")} className="grid gap-2">
            {route.errors.map((e, i) => (
              <li key={`${e.source}-${i}`} className="flex flex-wrap items-end gap-3 rounded-lg border border-line px-3 py-2 text-sm">
                <span className="min-w-0 flex-1">
                  {sourceName(e.source)} → {targetName(e.target)}
                  <span className="block text-xs text-muted">{e.mapping.length ? `${e.mapping.length} ${t("conn.rules")}` : t("conn.errorAsExample")}</span>
                </span>
                <div className="w-32">
                  <TextField
                    label={t("conn.err.retry")}
                    number
                    value={String(e.retry?.count ?? 0)}
                    onCommit={(v) =>
                      props.onSave(route.errors.map((x, j) => (j === i ? { ...x, retry: { count: Number(v) || 0, backoff_ms: x.retry?.backoff_ms ?? 200 } } : x)))
                    }
                  />
                </div>
                <LinkButton to={`${base}/${i}`} icon="pencil">
                  {t("conn.err.mapping")}
                </LinkButton>
                <IconButton
                  label={`${t("conn.removeErrorLink")} ${sourceName(e.source)}`}
                  icon="trash"
                  variant="danger"
                  onClick={() => props.onSave(route.errors.filter((_, j) => j !== i))}
                />
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}

export function RoutePage() {
  const { slug = "", opId = "" } = useParams();
  const navigate = useNavigate();
  const { conn, error, saveRoutes } = useConnector(slug);
  const [saveError, setSaveError] = useState("");
  const [ran, setRan] = useState(0);
  const crumbs = [
    { label: t("conn.title"), to: "/lacznik" },
    { label: conn?.name ?? slug, to: `/lacznik/${slug}` },
  ];
  if (!conn) return <Page crumbs={crumbs}>{error && <ErrorNote label={error} />}</Page>;
  const route = conn.routes.find((r) => r.exposed_op === opId);
  const ex = findOp(conn.exposed.services, opId);
  const tg = route ? findOp(conn.target.services, route.target_op) : null;
  if (!route || !ex || !tg) return <Page crumbs={crumbs}><ErrorNote label={t("conn.noRoute")} /></Page>;
  const save = async (next: Route | null) => {
    const routes = conn.routes.flatMap((r) => (r.exposed_op === opId ? (next ? [next] : []) : [r]));
    const message = await saveRoutes(routes);
    setSaveError(message);
    if (!next && !message) navigate(`/lacznik/${slug}`);
    return message;
  };
  const system = conn.target.systems.find((s) => s.id === tg.service.system)?.name ?? tg.service.name;
  const exposedLabel = `${t("conn.side.exposed")}: ${ex.op.name}`;
  const targetLabel = `${system}: ${tg.op.name}`;
  const sources: Source[] = [
    ...tg.op.errors.map((e) => ({ id: e.id, name: e.name, detail: [e.status, e.fault_code].filter(Boolean).join(" · ") })),
    ...TECHNICAL.map((id) => ({ id, name: t(`conn.err.default.${id}`), detail: t(`conn.tech.${id}`) })),
  ];
  const title = `${ex.op.name} → ${tg.op.name}`;
  return (
    <Page
      title={title}
      subtitle={`${ex.service.name} → ${system} · ${tg.service.name}`}
      crumbs={[...crumbs, { label: title }]}
      actions={
        <>
          <LinkButton to={`/lacznik/${slug}/operacja/${ex.op.id}`} icon="pencil">
            {t("conn.editExposed")}
          </LinkButton>
          <LinkButton to={`/lacznik/${slug}/operacja/${tg.op.id}`} icon="pencil">
            {t("conn.editTarget")}
          </LinkButton>
          <Button variant="ghost" icon="close" onClick={() => void save(null)}>
            {t("conn.disconnect")}
          </Button>
        </>
      }
    >
      <div className="grid gap-4">
        {(error || saveError) && <ErrorNote label={error || saveError} />}
        <MappingCard key={`${opId}-zadanie`} conn={conn} route={route} direction="zadanie" from={exposedLabel} to={targetLabel} onSave={save} />
        <MappingCard key={`${opId}-odpowiedz`} conn={conn} route={route} direction="odpowiedz" from={targetLabel} to={exposedLabel} onSave={save} />
        <ErrorsBoard conn={conn} route={route} sources={sources} targets={ex.op.errors} onSave={(errors) => void save({ ...route, errors })} />
        <TesterCard conn={conn} opId={opId} sample={ex.op.request} onRan={() => setRan((n) => n + 1)} />
        <RunsCard conn={conn} opId={opId} refresh={ran} />
      </div>
    </Page>
  );
}
