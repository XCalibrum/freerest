/** Dane systemu: obiekty przypięte do systemu i okno przypięcia kolejnego. Obiektów mogą być tysiące,
 * więc obie listy pytają serwer o porcję (szukanie po kluczu i nazwie, „Pokaż więcej”), nigdy o wszystko. */

import { useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import { Button, Card, Field, Modal, Row, RowList } from "../design_system";

registerMessages({
  "so.title": "Dane (obiekty)",
  "so.hint": "Obiekt przypięty do systemu sam wystawia REST i SOAP CRUD oraz temat i kolejkę (z DLT/DLQ).",
  "so.generates": "wystawia",
  "so.assign": "Przypnij obiekt",
  "so.search": "Szukaj po kluczu lub nazwie",
  "so.more": "Pokaż więcej",
  "so.none": "System nie ma jeszcze żadnych obiektów.",
  "so.noMatch": "Nic nie pasuje do wyszukiwania.",
  "so.pickHint": "Kliknij obiekt, żeby przypiąć go do systemu.",
});

type ObjectBrief = { key: string; name: string; systems: string[] };

const PAGE = 50;
const PICK = 20;

/** Porcja obiektów z serwera; o jeden więcej niż strona, żeby wiedzieć, czy jest dalej. */
function useObjectPage(params: Record<string, string>, size: number, version: number) {
  const [items, setItems] = useState<ObjectBrief[]>([]);
  const [more, setMore] = useState(false);
  const [error, setError] = useState("");
  const query = new URLSearchParams(params).toString();
  const fetchPage = (offset: number) =>
    api<ObjectBrief[]>(`/api/objects?${query}&offset=${offset}&limit=${size + 1}`)
      .then((rows) => {
        const list = Array.isArray(rows) ? rows : [];
        setItems((prev) => [...(offset ? prev : []), ...list.slice(0, size)]);
        setMore(list.length > size);
        setError("");
      })
      .catch((e: unknown) => setError(apiMessage(e)));
  useEffect(() => {
    // wpisywanie w wyszukiwarkę nie pyta serwera przy każdej literze
    const timer = setTimeout(() => void fetchPage(0), params.q ? 250 : 0);
    return () => clearTimeout(timer);
  }, [query, version]);
  return { items, more, error, loadMore: () => void fetchPage(items.length) };
}

export function SystemObjectsCard(props: { sysSlug: string; onChanged: () => void }) {
  const [q, setQ] = useState("");
  const [version, setVersion] = useState(0);
  const [picking, setPicking] = useState(false);
  const page = useObjectPage({ system: props.sysSlug, q }, PAGE, version);
  const searching = q !== "" || page.items.length >= PAGE || page.more;
  return (
    <Card
      id="dane"
      title={t("so.title")}
      subtitle={t("so.hint")}
      collapsible
      storageKey={`system.${props.sysSlug}.objects`}
      noPadding
      actions={
        <Button icon="plus" onClick={() => setPicking(true)}>
          {t("so.assign")}
        </Button>
      }
    >
      {searching && (
        <div className="border-b border-line px-4 py-3">
          <Field label={t("so.search")} value={q} onChange={setQ} />
        </div>
      )}
      {page.error && <p className="px-4 py-3 text-sm text-danger">{page.error}</p>}
      {page.items.length === 0 ? (
        <p className="p-4 text-sm text-muted">{q ? t("so.noMatch") : t("so.none")}</p>
      ) : (
        <RowList>
          {page.items.map((obj) => (
            <Row
              key={obj.key}
              title={obj.name}
              subtitle={`${t("so.generates")}: ${obj.key}-rest · ${obj.key}-soap · ${obj.key}-${props.sysSlug}-topic · ${obj.key}-${props.sysSlug}-queue`}
              to={`/systemy/${props.sysSlug}/obiekty/${obj.key}`}
            />
          ))}
        </RowList>
      )}
      {page.more && (
        <div className="border-t border-line px-4 py-2">
          <Button variant="ghost" onClick={page.loadMore}>
            {t("so.more")}
          </Button>
        </div>
      )}
      {picking && (
        <AssignObjectModal
          sysSlug={props.sysSlug}
          onClose={() => setPicking(false)}
          onAssigned={() => {
            setPicking(false);
            setVersion((v) => v + 1);
            props.onChanged();
          }}
        />
      )}
    </Card>
  );
}

function AssignObjectModal(props: { sysSlug: string; onClose: () => void; onAssigned: () => void }) {
  const [q, setQ] = useState("");
  const [error, setError] = useState("");
  const page = useObjectPage({ exclude_system: props.sysSlug, q }, PICK, 0);
  const assign = async (key: string) => {
    try {
      await api(`/api/systems/${props.sysSlug}/objects`, { method: "POST", json: { key } });
      props.onAssigned();
    } catch (e) {
      setError(apiMessage(e));
    }
  };
  return (
    <Modal title={t("so.assign")} onClose={props.onClose}>
      <Field label={t("so.search")} value={q} onChange={setQ} />
      <p className="text-xs text-muted">{t("so.pickHint")}</p>
      {(error || page.error) && <p className="text-sm text-danger">{error || page.error}</p>}
      {page.items.length === 0 ? (
        <p className="text-sm text-muted">{t("so.noMatch")}</p>
      ) : (
        <div className="-mx-4 border-y border-line">
          <RowList>
            {page.items.map((obj) => (
              <Row key={obj.key} title={obj.name} subtitle={obj.key} onClick={() => void assign(obj.key)} />
            ))}
          </RowList>
        </div>
      )}
      {page.more && (
        <Button variant="ghost" onClick={page.loadMore}>
          {t("so.more")}
        </Button>
      )}
    </Modal>
  );
}
