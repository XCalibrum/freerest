/** Ekran obiektu: nazwa i opis zapisywane w miejscu, pola edytowane każde osobno (okno pola z regułami
 * walidacji), wejście do rekordów, a w kontekście systemu pełne adresy udostępnionych interfejsów.
 * Rekordy (lista stronicowana, dodawanie, edycja) są osobnym podwidokiem: records-page.tsx. */

import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, apiMessage } from "../../shared/api";
import { t } from "../../shared/i18n";
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  CopyText,
  EmptyState,
  ErrorNote,
  IconButton,
  LinkButton,
  Page,
  SwitchField,
  Table,
  TextField,
  TRow,
} from "../design_system";
import { ObjectInterfaces, type ObjectExposure } from "./ecosystem";
import { FieldModal, typeLabel } from "./field-modal";
import { RelationsCard } from "./relations";
import type { FieldDef, ObjectDef } from ".";

export function ObjectDetailPage() {
  const { key, sysSlug } = useParams();
  const navigate = useNavigate();
  const [def, setDef] = useState<ObjectDef | null>(null);
  const [exposure, setExposure] = useState<ObjectExposure | null>(null);
  const [apiBase, setApiBase] = useState(window.location.origin);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [confirmDetach, setConfirmDetach] = useState(false);
  // pole w oknie: null = nowe pole, FieldDef = edycja tego jednego pola
  const [editing, setEditing] = useState<FieldDef | null | undefined>(undefined);
  const [removing, setRemoving] = useState<FieldDef | null>(null);
  const [fieldError, setFieldError] = useState("");
  const [error, setError] = useState("");
  const load = () => {
    if (!key) return;
    void api<ObjectDef>(`/api/objects/${key}`)
      .then(setDef)
      .catch((e: unknown) => setError(apiMessage(e)));
    if (sysSlug) {
      void api<ObjectExposure>(`/api/objects/${key}/exposure?system=${sysSlug}`)
        .then(setExposure)
        .catch(() => setExposure(null));
      void api<{ api_base?: string }>(`/api/systems/${sysSlug}/access`)
        .then((a) => a?.api_base && setApiBase(a.api_base))
        .catch(() => undefined);
    } else setExposure(null);
  };
  useEffect(load, [key, sysSlug]);
  if (!def) return error ? <ErrorNote label={error} onRetry={load} /> : null;
  const put = async (body: Partial<ObjectDef>) => {
    const saved = await api<ObjectDef>(`/api/objects/${def.id}`, { method: "PUT", json: body });
    setDef(saved);
    setError("");
    return saved;
  };
  const saveFields = async (fields: FieldDef[], after?: (saved: ObjectDef) => Partial<ObjectDef> | null) => {
    try {
      const saved = await put({ fields });
      // identyfikator ustawiany z okna pola: klucz nowego pola nadaje serwer, więc drugi zapis po nim
      const extra = after?.(saved);
      if (extra) await put(extra);
      setFieldError("");
      setEditing(undefined);
      setRemoving(null);
      load();
    } catch (e) {
      setFieldError(apiMessage(e));
      setError(apiMessage(e));
    }
  };
  const saveField = async (field: FieldDef, isId: boolean) => {
    const isNew = editing === null;
    let current = def;
    let key = editing?.key ?? "";
    // nowy klucz istniejącego pola: najpierw migracja na serwerze (rekordy, identyfikator, komunikaty)
    if (!isNew && editing && field.key !== editing.key) {
      try {
        current = await api<ObjectDef>(`/api/objects/${def.id}/fields/${encodeURIComponent(editing.key)}/rename`, {
          method: "POST",
          json: { key: field.key },
        });
        setDef(current);
        key = current.fields.find((f) => !def.fields.some((d) => d.key === f.key))?.key ?? field.key;
      } catch (e) {
        setFieldError(apiMessage(e));
        return;
      }
    }
    const fields = isNew
      ? [...current.fields, field]
      : current.fields.map((f) => (f.key === key ? { ...field, key } : f));
    const wasId = !isNew && current.id_field === key;
    void saveFields(fields, (saved) => {
      if (isId === wasId) return null;
      if (!isId) return { id_field: "" };
      const idKey = isNew ? saved.fields[saved.fields.length - 1]?.key : key;
      return idKey ? { id_field: idKey } : null;
    });
  };
  // Przełącznik na wierszu pola: identyfikator w adresie bez okna. Włączenie od razu unikalne, jeden zapis.
  const toggleRowId = async (field: FieldDef) => {
    const body: Partial<ObjectDef> =
      def.id_field === field.key
        ? { id_field: "" }
        : {
            id_field: field.key,
            fields: def.fields.map((x) => (x.key === field.key ? { ...x, unique: true } : x)),
          };
    try {
      await put(body);
      load();
    } catch (e) {
      setError(apiMessage(e));
    }
  };
  // obiekt wchodzony z systemu: tylko podgląd — definicję edytuje się na ekranie /obiekty
  const readOnly = Boolean(sysSlug);
  const crumbs = sysSlug
    ? [
        { label: t("nav.systems"), to: "/systemy" },
        { label: sysSlug, to: `/systemy/${sysSlug}` },
        { label: def.name },
      ]
    : [{ label: t("objects.title"), to: "/obiekty" }, { label: def.name }];
  return (
    <Page
      crumbs={crumbs}
      actions={
        <>
          <LinkButton
            to={sysSlug ? `/systemy/${sysSlug}/obiekty/${def.key}/rekordy` : `/obiekty/${def.key}/rekordy`}
            icon="chevron"
          >
            {t("objects.showRecords")}
          </LinkButton>
          {sysSlug ? (
            <Button icon="close" onClick={() => setConfirmDetach(true)}>
              {t("objects.detach")}
            </Button>
          ) : (
            <IconButton
              label={t("objects.deleteObject")}
              icon="trash"
              variant="danger"
              onClick={() => setConfirmDelete(true)}
            />
          )}
        </>
      }
    >
      {error && <ErrorNote label={error} onRetry={load} />}
      {!sysSlug && (
        <div className="mb-3 flex flex-wrap items-center gap-1">
          <span className="text-xs uppercase tracking-wide text-muted">{t("objects.systems")}</span>
          {def.systems.length === 0 ? (
            <span className="text-xs text-muted">{t("objects.noFields")}</span>
          ) : (
            def.systems.map((s) => (
              <button
                key={s}
                onClick={() => navigate(`/systemy/${s}`)}
                className="rounded-full border border-line px-2 py-0.5 font-mono text-[11px] text-ink hover:bg-raised"
              >
                {s}
              </button>
            ))
          )}
        </div>
      )}
      <div className="grid gap-4">
        {sysSlug && exposure && (
          <ObjectInterfaces
            systemSlug={sysSlug}
            apiBase={apiBase}
            exposure={exposure}
            objectKey={def.key}
            idField={def.id_field}
            searchKeys={def.fields.filter((f) => f.searchable).map((f) => f.key)}
          />
        )}
        <Card title={t("objects.settings")} collapsible storageKey={`object.${def.key}.settings`}>
          <div className="grid gap-2 sm:grid-cols-2">
            <TextField
              label={t("objects.name")}
              value={def.name}
              disabled={readOnly}
              onCommit={(v) => void put({ name: v }).catch((e: unknown) => setError(apiMessage(e)))}
            />
            <div className="flex flex-col gap-1 text-sm">
              <span className="text-muted">{t("objects.apiKey")}</span>
              <CopyText text={def.key} />
            </div>
            <TextField
              label={t("objects.description")}
              value={def.description}
              disabled={readOnly}
              onCommit={(v) => void put({ description: v }).catch((e: unknown) => setError(apiMessage(e)))}
            />
          </div>
        </Card>
        <Card
          title={t("objects.fields")}
          count={def.fields.length}
          collapsible
          storageKey={`object.${def.key}.fields`}
          noPadding
          actions={
            readOnly ? undefined : (
              <Button
                icon="plus"
                onClick={() => {
                  setFieldError("");
                  setEditing(null);
                }}
              >
                {t("objects.addField")}
              </Button>
            )
          }
        >
          {def.fields.length === 0 ? (
            <EmptyState label={t("common.empty")} icon="objects" />
          ) : (
            <Table
              head={
                readOnly
                  ? [t("objects.fieldCol")]
                  : [t("objects.fieldCol"), t("objects.idField"), null]
              }
            >
              {def.fields.map((f) => {
                const openField = () => {
                  setFieldError("");
                  setEditing(f);
                };
                return (
                  <TRow
                    key={f.key}
                    onClick={readOnly ? undefined : openField}
                    cells={[
                      <div key="pole" className="min-w-0">
                        <span className="inline-flex flex-wrap items-center gap-1.5">
                          <span className="font-medium">{f.label || f.key}</span>
                          {def.id_field === f.key && (
                            <Badge tone="blue">{t("objects.idBadge")}</Badge>
                          )}
                          {f.searchable === true && (
                            <Badge tone="green">{t("objects.searchBadge")}</Badge>
                          )}
                          {f.rules && Object.keys(f.rules).length > 0 && (
                            <Badge tone="amber">{t("objects.rulesBadge")}</Badge>
                          )}
                        </span>
                        <div className="mt-0.5 text-xs text-muted">
                          {[
                            f.key,
                            typeLabel(f.type),
                            f.type === "choice" ? (f.options ?? []).join(" / ") : "",
                            f.type === "reference" ? `→ ${f.reference ?? ""}` : "",
                            f.type === "reference" && f.reverse_name
                              ? `${t("of.reverseName")}: ${f.reverse_name}`
                              : "",
                            f.type === "choice" && f.restricted === false
                              ? t("objects.openList")
                              : "",
                            f.required ? t("objects.required") : "",
                            f.unique ? t("objects.uniqueField") : "",
                            f.masked ? t("objects.maskedField") : "",
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </div>
                      </div>,
                      ...(readOnly
                        ? []
                        : [
                            <span key="id" onClick={(e) => e.stopPropagation()}>
                              <SwitchField
                                label={`${t("objects.idField")}: ${f.label || f.key}`}
                                labelVisible={false}
                                checked={def.id_field === f.key}
                                onChange={() => void toggleRowId(f)}
                              />
                            </span>,
                            <span key="akcje" className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                              <IconButton
                                label={`${t("objects.editField")}: ${f.label || f.key}`}
                                icon="pencil"
                                onClick={openField}
                              />
                              <IconButton
                                label={`${t("objects.deleteField")}: ${f.label || f.key}`}
                                icon="trash"
                                variant="danger"
                                onClick={() => setRemoving(f)}
                              />
                            </span>,
                          ]
                        )
                      ]}
                  />
                );
              })}
            </Table>
          )}
        </Card>
        <RelationsCard
          def={def}
          readOnly={readOnly}
          sysSlug={sysSlug}
          onPublishExpand={(paths) =>
            void put({ publish_expand: paths }).catch((e: unknown) => setError(apiMessage(e)))
          }
        />
      </div>
      {editing !== undefined && (
        <FieldModal
          field={editing}
          isId={editing !== null && def.id_field === editing.key}
          existingKeys={def.fields.map((f) => f.key)}
          error={fieldError}
          onClose={() => setEditing(undefined)}
          onSave={(field, isId) => void saveField(field, isId)}
        />
      )}
      {removing && (
        <ConfirmDialog
          title={`${t("objects.deleteField")}: ${removing.label || removing.key}`}
          message={t("objects.deleteFieldConfirm")}
          onCancel={() => setRemoving(null)}
          onConfirm={() => void saveFields(def.fields.filter((f) => f.key !== removing.key))}
        />
      )}
      {confirmDetach && (
        <ConfirmDialog
          title={t("objects.detach")}
          message={t("objects.detachConfirm")}
          onCancel={() => setConfirmDetach(false)}
          onConfirm={() =>
            void api(`/api/systems/${sysSlug}/objects/${def.key}`, { method: "DELETE" })
              .then(() => navigate("/obiekty"))
              .catch((e: unknown) => setError(apiMessage(e)))
          }
        />
      )}
      {confirmDelete && (
        <ConfirmDialog
          title={t("objects.deleteObject")}
          message={t("objects.deleteConfirm")}
          onCancel={() => setConfirmDelete(false)}
          onConfirm={() =>
            void api(`/api/objects/${def.id}`, { method: "DELETE" }).then(() => navigate("/obiekty"))
          }
        />
      )}
    </Page>
  );
}
