/** credentials (F12): ekran Poświadczenia w zakładce Łącznik. Sekret tylko do zapisu: lista pokazuje metadane. */

import { useEffect, useState } from "react";
import { api, ApiError, apiMessage } from "../../shared/api";
import { t } from "../../shared/i18n";
import {
  Button,
  ConfirmDialog,
  EmptyState,
  ErrorNote,
  IconButton,
  Modal,
  Page,
  Row,
  RowList,
} from "../design_system";
import { CredentialForm, KindFields, type Draft } from "./form";
import { FALLBACK_KINDS, toPayload, type Credential, type KindInfo } from "./kinds";
import "./messages";
import { ConnectorTabs } from "./tabs";

export { ConnectorTabs } from "./tabs";
export type { Credential, CredentialKind, KindInfo } from "./kinds";

/** Lista poświadczeń z API (np. wybór poświadczenia w łączniku). */
export function useCredentials() {
  const [items, setItems] = useState<Credential[]>([]);
  const [error, setError] = useState("");
  const reload = () =>
    void api<Credential[]>("/api/credentials")
      .then((list) => {
        setItems(list);
        setError("");
      })
      .catch((e: unknown) => setError(apiMessage(e)));
  useEffect(reload, []);
  return { items, error, reload };
}

const emptyDraft = (): Draft => ({ name: "", kind: "bearer", values: {} });

function subtitle(c: Credential): string {
  const parts = [t(`cred.kind.${c.kind}`), t("cred.secretHidden")];
  parts.push(c.used_by?.length ? `${t("cred.usedBy")}: ${c.used_by.join(", ")}` : t("cred.unused"));
  if (c.rotated_at) parts.push(`${t("cred.rotated")} ${new Date(c.rotated_at).toLocaleString()}`);
  return parts.join(" · ");
}

export function CredentialsPage() {
  const { items, error: loadError, reload } = useCredentials();
  const [kinds, setKinds] = useState<KindInfo[]>(FALLBACK_KINDS);
  const [adding, setAdding] = useState(false);
  const [draft, setDraft] = useState<Draft>(emptyDraft());
  const [issues, setIssues] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [rotating, setRotating] = useState<Credential | null>(null);
  const [secret, setSecret] = useState<Record<string, string>>({});
  const [deleting, setDeleting] = useState<Credential | null>(null);

  useEffect(() => {
    void api<KindInfo[]>("/api/credentials/kinds")
      .then((list) => list.length && setKinds(list))
      .catch(() => undefined);
  }, []);

  const fail = (e: unknown) => {
    setIssues(e instanceof ApiError ? e.issues : []);
    setError(apiMessage(e));
  };
  const infoOf = (kind: string) => kinds.find((k) => k.kind === kind) ?? kinds[0]!;

  const create = async () => {
    const { secret: s, meta } = toPayload(infoOf(draft.kind), draft.values);
    try {
      await api("/api/credentials", { method: "POST", json: { name: draft.name, kind: draft.kind, secret: s, meta } });
    } catch (e) {
      fail(e);
      return;
    }
    setAdding(false);
    setDraft(emptyDraft());
    setIssues([]);
    setError("");
    reload();
  };

  const rotate = async () => {
    if (!rotating) return;
    try {
      await api(`/api/credentials/${rotating.id}/secret`, { method: "PUT", json: { secret } });
    } catch (e) {
      fail(e);
      return;
    }
    setRotating(null);
    setSecret({});
    setIssues([]);
    setError("");
    reload();
  };

  const remove = async () => {
    const target = deleting;
    setDeleting(null);
    if (!target) return;
    try {
      await api(`/api/credentials/${target.id}`, { method: "DELETE" });
      setError("");
    } catch (e) {
      setError(apiMessage(e));
    }
    reload();
  };

  const note = error || loadError;
  return (
    <Page
      title={t("cred.title")}
      actions={
        <Button
          variant="primary"
          icon="plus"
          onClick={() => {
            setIssues([]);
            setError("");
            setAdding(true);
          }}
        >
          {t("cred.add")}
        </Button>
      }
    >
      <ConnectorTabs />
      {note && !adding && !rotating && (
        <div className="mb-4">
          <ErrorNote label={note} />
        </div>
      )}
      {items.length === 0 ? (
        <EmptyState label={t("cred.empty")} icon="lock" />
      ) : (
        <div className="rounded-xl border border-line bg-surface">
          <RowList>
            {items.map((c) => (
              <Row
                key={c.id}
                title={c.name}
                subtitle={subtitle(c)}
                actions={
                  <>
                    <IconButton
                      label={`${t("cred.rotate")}: ${c.name}`}
                      icon="lock"
                      onClick={() => {
                        setIssues([]);
                        setError("");
                        setSecret({});
                        setRotating(c);
                      }}
                    />
                    <IconButton
                      label={`${t("cred.delete")}: ${c.name}`}
                      icon="trash"
                      variant="danger"
                      onClick={() => setDeleting(c)}
                    />
                  </>
                }
              />
            ))}
          </RowList>
        </div>
      )}
      {adding && (
        <Modal title={t("cred.add")} onClose={() => setAdding(false)} onSubmit={() => void create()}>
          {error && <ErrorNote label={error} />}
          <CredentialForm draft={draft} kinds={kinds} onChange={setDraft} issues={issues} />
        </Modal>
      )}
      {rotating && (
        <Modal
          title={t("cred.rotateTitle").replace("{name}", rotating.name)}
          onClose={() => setRotating(null)}
          onSubmit={() => void rotate()}
        >
          {error && <ErrorNote label={error} />}
          <KindFields info={infoOf(rotating.kind)} values={secret} onChange={setSecret} issues={issues} secretOnly />
        </Modal>
      )}
      {deleting && (
        <ConfirmDialog
          title={t("cred.deleteTitle")}
          message={`${deleting.name}: ${t("cred.deleteMessage")}`}
          onConfirm={() => void remove()}
          onCancel={() => setDeleting(null)}
        />
      )}
    </Page>
  );
}
