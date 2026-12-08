/** Kolumna „Systemy docelowe”: każdy system to zwijana karta z jednostringowym podsumowaniem
 * (nazwa, licznik usług, adres · poświadczenie); edycja nazwy, adresu i poświadczenia dzieje się w oknie.
 * Karta ma `id` (kotwica) i `storageKey` — stan zwinięcia przeżywa odświeżenie strony. */

import { useState } from "react";
import { t } from "../../shared/i18n";
import { Button, Card, ConfirmDialog, ErrorNote, IconButton, Modal, TextField, readOpen } from "../design_system";
import { useCredentials } from "../credentials";
import { AddService, ServiceBox, type Linking, type Save } from "./board";
import { CredentialPicker } from "./target-extras";
import { newSystem, type Connector, type Service, type TargetSystem } from "./types";
import "./messages";

/** Okno edycji systemu: nazwa, adres bazowy i poświadczenie; „Zapisz” wysyła zmianę, błąd serwera zostaje w oknie. */
function SystemDialog(props: {
  system: TargetSystem;
  onSave: (change: Partial<TargetSystem>) => Promise<string>;
  onClose: () => void;
}) {
  const [name, setName] = useState(props.system.name);
  const [baseUrl, setBaseUrl] = useState(props.system.base_url);
  const [credentialId, setCredentialId] = useState(props.system.credential_id);
  const [error, setError] = useState("");
  const submit = async () => {
    const message = await props.onSave({ name: name.trim(), base_url: baseUrl.trim(), credential_id: credentialId });
    if (message) setError(message);
    else props.onClose();
  };
  return (
    <Modal title={`${t("conn.editSystem")}: ${props.system.name}`} onClose={props.onClose} onSubmit={() => void submit()}>
      <TextField label={t("conn.systemName")} value={name} onCommit={setName} />
      <TextField label={t("conn.systemUrl")} value={baseUrl} onCommit={setBaseUrl} />
      <CredentialPicker value={credentialId} onSelect={setCredentialId} />
      {error && <ErrorNote label={error} />}
    </Modal>
  );
}

export function TargetSystems(props: {
  conn: Connector;
  linking: Linking;
  onSave: Save;
  onPatch: (body: Record<string, unknown>) => Promise<string>;
}) {
  const { conn } = props;
  const { systems, services } = conn.target;
  const { items: credentials } = useCredentials();
  const [error, setError] = useState("");
  const [removing, setRemoving] = useState<TargetSystem | null>(null);
  const [editing, setEditing] = useState<TargetSystem | null>(null);
  const save = async (target: Connector["target"]) => {
    const message = await props.onPatch({ target });
    setError(message);
    return message;
  };
  const remove = (id: string) => {
    setRemoving(null);
    void save({ systems: systems.filter((s) => s.id !== id), services: services.filter((s) => s.system !== id) });
  };
  const credName = (id: string) => credentials.find((c) => c.id === id)?.name ?? t("conn.noCredential");
  return (
    <div className="grid content-start gap-3">
      <div>
        <h2 className="text-base font-semibold">{t("conn.systems")}</h2>
        <p className="text-xs text-muted">{t("conn.side.target.hint")}</p>
      </div>
      <TextField
        label={t("conn.timeout")}
        number
        value={String(conn.timeout_ms)}
        onCommit={(v) => void props.onPatch({ timeout_ms: Number(v) || 0 }).then(setError)}
      />
      {error && <ErrorNote label={error} />}
      {systems.map((system) => {
        const count = services.filter((s) => s.system === system.id).length;
        const summary = [system.base_url, credName(system.credential_id)].filter(Boolean).join(" · ");
        return (
          <TargetSystemCard
            key={system.id}
            linking={props.linking}
            conn={conn}
            system={system}
            services={services}
            count={count}
            summary={summary}
            onEdit={() => setEditing(system)}
            onRemove={() => setRemoving(system)}
            onSave={props.onSave}
          />
        );
      })}
      <div>
        <Button variant="secondary" icon="plus" onClick={() => void save({ services, systems: [...systems, newSystem(systems.length + 1)] })}>
          {t("conn.addSystem")}
        </Button>
      </div>
      {removing && (
        <ConfirmDialog
          title={t("conn.removeSystemTitle")}
          message={`${removing.name}: ${t("conn.removeSystemMessage")}`}
          onConfirm={() => remove(removing.id)}
          onCancel={() => setRemoving(null)}
        />
      )}
      {editing && (
        <SystemDialog
          system={editing}
          onSave={(change) =>
            save({ services, systems: systems.map((s) => (s.id === editing.id ? { ...s, ...change } : s)) })
          }
          onClose={() => setEditing(null)}
        />
      )}
    </div>
  );
}

/** Karta zwijanego systemu docelowego. Gdy jest zwinięta, podsumowanie niesie 1-pikselowe kotwice
 * (`data-field="target:<opId>"`) — linie łączenia z lewej kolumny zbiegają się w lewej krawędzi karty
 * na wysokości nagłówka, więc zwinięcie niczego nie ukrywa i nic się nie „rozjeżdża”. */
function TargetSystemCard(props: {
  linking: Linking;
  conn: Connector;
  system: TargetSystem;
  services: Service[];
  count: number;
  summary: string;
  onEdit: () => void;
  onRemove: () => void;
  onSave: Save;
}) {
  const { system, services } = props;
  const storageKey = `target-system-${system.id}`;
  // Lustro stanu karty (czyta to samo ciasteczko; `readOpen` zwraca stan OTWARCIA, stąd przeczenie).
  const [collapsed, setCollapsed] = useState(() => !readOpen(storageKey, true));
  const systemServices = services.filter((s) => s.system === system.id);
  // Kotwica na operację: `Lines` szuka celu po identyfikatorze OPERACJI (`target:<opId>`),
  // więc kotwice muszą mieć dokładnie te klucze, co wiersze chowane wraz z ciałem karty.
  const anchors = systemServices.flatMap((s) =>
    s.operations.map((op) => (
      <span key={op.id} data-field={`target:${op.id}`} className="inline-block h-px w-px" aria-hidden />
    )),
  );
  return (
    <Card
      id={storageKey}
      title={system.name}
      subtitle={
        collapsed ? (
          // Kotwice STODŁU podsumowania: `Lines` łapie je jako cel i linie zbiegają się
          // zawsze w lewej krawędzi nagłówka. Gdy byłyby PO tekście, ich pozycja X
          // zależałaby od długości podsumowania — długi adres bazowy wypychałby linie
          // poza kartę („w kosmos”).
          <span className="inline-flex items-baseline align-baseline">
            {anchors}
            {props.summary}
          </span>
        ) : (
          props.summary
        )
      }
      count={props.count}
      collapsible
      storageKey={storageKey}
      onToggle={(open) => setCollapsed(!open)}
      actions={
        <>
          <IconButton label={`${t("conn.editSystem")}: ${system.name}`} icon="pencil" onClick={props.onEdit} />
          <IconButton label={`${t("conn.removeSystem")}: ${system.name}`} icon="trash" variant="danger" onClick={props.onRemove} />
        </>
      }
    >
      <div className="grid gap-3">
        {systemServices.map((s) => (
          <ServiceBox key={s.id} {...props.linking} conn={props.conn} side="target" service={s} services={services} onSave={props.onSave} />
        ))}
        <AddService side="target" system={system.id} services={services} onSave={props.onSave} />
      </div>
    </Card>
  );
}
