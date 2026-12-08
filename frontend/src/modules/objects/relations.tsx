/** Relacje obiektu wyliczane z pól referencji: do przodu (to pole wskazuje rekord) i wsteczne (inny obiekt
 * wskazuje na ten). Pokazuje, jak je pobrać (`?expand=`, sub-zasoby) i które z nich niosą komunikaty
 * tematów i kolejek par (`publish_expand`). */

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import { Badge, Button, Card, CopyText, EmptyState, InfoTooltip, Table, TRow } from "../design_system";
import type { ObjectDef } from ".";
import { MessageEditor, MessageSummary } from "./message-editor";

registerMessages({
  "rel.title": "Relacje",
  "rel.hint":
    "Powiązania wyliczane z pól referencji: rekord, na który wskazuje pole tego obiektu, albo rekordy innych obiektów wskazujące na ten.",
  "rel.empty": "Brak relacji. Dodaj pole typu referencja tutaj albo w obiekcie, który ma wskazywać na ten.",
  "rel.name": "Relacja",
  "rel.target": "Obiekt",
  "rel.inMessages": "W komunikatach",
  "rel.yes": "tak",
  "rel.no": "nie",
  "rel.one": "jeden",
  "rel.many": "lista",
  "rel.forward": "rekord {target} wskazany w polu {field}",
  "rel.reverse": "rekordy {target}, których pole {field} wskazuje na ten rekord",
  "rel.publishHint":
    "Gdy rekord zostanie utworzony, zmieniony lub usunięty, tematy i kolejki par dostają go razem z tymi relacjami, także w głąb (np. pozycje zamówienia z produktami). Odpowiedzi mocka się nie zmieniają. Jeśli zaznaczona jest lista, zmiana jej pozycji publikuje też zdarzenie „changed” tego rekordu.",
  "rel.onlyRecord": "Komunikat niesie sam rekord, bez relacji.",
  "rel.editMessage": "Ustaw zawartość komunikatu",
  "rel.example": "Pobranie w mocku REST",
});

export type Relation = {
  name: string;
  kind: "one" | "many";
  source: string;
  field: string;
  target: string;
  target_name?: string;
};

/** Relacje obiektu z API; odświeżane, gdy zmienią się jego pola. */
export function useRelations(def: ObjectDef | null) {
  const [rels, setRels] = useState<Relation[]>([]);
  const fieldsKey = def ? JSON.stringify(def.fields) : "";
  useEffect(() => {
    if (!def) return;
    void api<Relation[]>(`/api/objects/${def.key}/relations`)
      .then((rows) => setRels(Array.isArray(rows) ? rows : []))
      .catch(() => setRels([]));
  }, [def?.key, fieldsKey]);
  return rels;
}

const fill = (text: string, vars: Record<string, string>) =>
  text.replace(/\{(\w+)\}/g, (m, k: string) => vars[k] ?? m);

/** Opis relacji jednym zdaniem: co zwraca i przez które pole. */
export function describeRelation(r: Relation): string {
  return fill(t(r.kind === "one" ? "rel.forward" : "rel.reverse"), { field: r.field, target: r.target });
}

export function RelationsCard(props: {
  def: ObjectDef;
  readOnly: boolean;
  sysSlug?: string;
  onPublishExpand: (paths: string[]) => void;
}) {
  const { def } = props;
  const rels = useRelations(def);
  const [editing, setEditing] = useState(false);
  const selected = def.publish_expand ?? [];
  const objectUrl = (key: string) => (props.sysSlug ? `/systemy/${props.sysSlug}/obiekty/${key}` : `/obiekty/${key}`);
  // ta sama ścieżka co w komunikacie pobiera agregat z mocka REST; bez zaznaczeń — wszystkie relacje 1. poziomu
  const example = `/${def.key}/{id}?expand=${(selected.length ? selected : rels.map((r) => r.name)).join(",")}`;
  return (
    <Card
      title={t("rel.title")}
      subtitle={t("rel.hint")}
      count={rels.length}
      collapsible
      storageKey={`object.${def.key}.relations`}
      noPadding
    >
      {rels.length === 0 ? (
        <EmptyState label={t("rel.empty")} icon="objects" />
      ) : (
        <>
          <Table head={[t("rel.name"), t("rel.target")]}>
            {rels.map((r) => (
              <TRow
                key={r.name}
                cells={[
                  <span key="nazwa" className="inline-flex items-center gap-1.5">
                    <span className="font-medium">{r.target_name || r.target}</span>
                    <code className="text-xs text-muted">({r.name})</code>
                    <Badge tone={r.kind === "one" ? "blue" : "violet"}>
                      {r.kind === "one" ? t("rel.one") : t("rel.many")}
                    </Badge>
                  </span>,
                  <Link key="cel" to={objectUrl(r.target)} className="font-mono text-xs hover:underline">
                    {r.target}
                  </Link>,
                ]}
              />
            ))}
          </Table>
          <section className="grid gap-2 border-t border-line px-4 py-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="flex items-center gap-1 text-xs font-semibold">
                {t("rel.inMessages")}
                <InfoTooltip entries={[{ term: t("rel.inMessages"), text: t("rel.publishHint") }]} />
              </h3>
              {!props.readOnly && (
                <Button icon="pencil" onClick={() => setEditing(true)}>
                  {t("rel.editMessage")}
                </Button>
              )}
            </div>
            {selected.length ? (
              <MessageSummary def={def} paths={selected} />
            ) : (
              <p className="text-xs text-muted">{t("rel.onlyRecord")}</p>
            )}
            <p className="flex flex-wrap items-center gap-1 text-xs text-muted">
              {t("rel.example")}: <CopyText text={example} />
            </p>
          </section>
        </>
      )}
      {editing && (
        <MessageEditor
          def={def}
          onClose={() => setEditing(false)}
          onSave={(paths) => {
            setEditing(false);
            props.onPublishExpand(paths);
          }}
        />
      )}
    </Card>
  );
}
