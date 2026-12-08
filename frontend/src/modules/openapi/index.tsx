/** openapi: wklej definicję OpenAPI (JSON/YAML) albo WSDL (XML), zobacz podgląd paczki, zapisz jako mock. */

import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, apiMessage } from "../../shared/api";
import { registerMessages, t } from "../../shared/i18n";
import { Area, Button, Card, Field, Page } from "../design_system";

registerMessages({
  "oa.title": "Import definicji",
  "oa.system": "Klucz systemu",
  "oa.name": "Nazwa systemu",
  "oa.definition":
    "Definicja: OpenAPI 3.x / Swagger 2.0 (JSON albo YAML), WSDL 1.1 (XML) albo AsyncAPI 2.x/3.0 (tematy i kolejki) — można też wkleić adres definicji (https://…)",
  "oa.preview": "Podgląd",
  "oa.apply": "Zapisz jako mock",
  "oa.result": "Podgląd paczki",
  "oa.width": "Szerokość podglądu",
  "oa.drag": "Przeciągnij, aby zmienić szerokość kolumn (dwuklik: po równo)",
});

export function OpenApiImportPage() {
  const navigate = useNavigate();
  const [system, setSystem] = useState("");
  const [name, setName] = useState("");
  const [definition, setDefinition] = useState("");
  const [pkg, setPkg] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  // granica kolumn: ile procent szerokości zajmuje podgląd (zapamiętane w przeglądarce)
  const [width, setWidth] = useState(() => {
    try {
      return Number(localStorage.getItem("import.previewWidth")) || 50;
    } catch {
      return 50;
    }
  });
  const split = useRef<HTMLDivElement>(null);
  const changeWidth = (raw: number) => {
    const value = Math.min(80, Math.max(20, Math.round(raw)));
    setWidth(value);
    try {
      localStorage.setItem("import.previewWidth", String(value));
    } catch {
      /* brak dostępu do localStorage: szerokość tylko na czas wizyty */
    }
  };
  const drag = (clientX: number) => {
    const box = split.current?.getBoundingClientRect();
    if (box && box.width > 0) changeWidth(((box.right - clientX) / box.width) * 100);
  };
  const preview = async () => {
    try {
      const body = await api<Record<string, unknown>>("/api/openapi/preview", {
        method: "POST",
        json: { definition, system },
      });
      setPkg(body);
      setError("");
    } catch (e: unknown) {
      setError(apiMessage(e));
    }
  };
  const apply = async () => {
    try {
      await api("/api/openapi/import", { method: "POST", json: { definition, system, name } });
      setError("");
      navigate(`/systemy/${system}`);
    } catch (e: unknown) {
      setError(apiMessage(e));
    }
  };
  return (
    <Page title={t("oa.title")}>
      <div
        ref={split}
        className="grid gap-3 lg:gap-0 lg:[grid-template-columns:var(--split)]"
        style={{ ["--split" as string]: `minmax(0,${100 - width}fr) 0.75rem minmax(0,${width}fr)` }}
      >
        <Card>
          <form
            className="grid gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              void preview();
            }}
          >
            <Field label={t("oa.system")} value={system} onChange={setSystem} />
            <Field label={t("oa.name")} value={name} onChange={setName} />
            <Area label={t("oa.definition")} value={definition} onChange={setDefinition} rows={16} />
            {error && <p className="text-sm text-danger">{error}</p>}
            <div className="flex justify-end gap-2">
              <Button type="submit">{t("oa.preview")}</Button>
              <Button variant="primary" icon="check" onClick={() => void apply()}>
                {t("oa.apply")}
              </Button>
            </div>
          </form>
        </Card>
        <div
          role="separator"
          tabIndex={0}
          aria-orientation="vertical"
          aria-label={t("oa.width")}
          aria-valuemin={20}
          aria-valuemax={80}
          aria-valuenow={width}
          title={t("oa.drag")}
          className="group hidden cursor-col-resize touch-none select-none justify-center lg:flex"
          onPointerDown={(e) => {
            e.preventDefault();
            e.currentTarget.setPointerCapture(e.pointerId);
          }}
          onPointerMove={(e) => {
            if (e.currentTarget.hasPointerCapture(e.pointerId)) drag(e.clientX);
          }}
          onDoubleClick={() => changeWidth(50)}
          onKeyDown={(e) => {
            // strzałka przesuwa granicę: w lewo = szerszy podgląd
            if (e.key === "ArrowLeft") changeWidth(width + 5);
            if (e.key === "ArrowRight") changeWidth(width - 5);
          }}
        >
          <span className="w-1 rounded-full bg-raised group-hover:bg-[rgb(var(--c-accent))] group-focus-visible:bg-[rgb(var(--c-accent))]" />
        </div>
        <Card title={t("oa.result")}>
          <pre className="max-h-[75vh] min-h-48 resize-y overflow-auto rounded-lg bg-raised p-3 font-mono text-xs">
            {pkg ? JSON.stringify(pkg, null, 2) : ""}
          </pre>
        </Card>
      </div>
    </Page>
  );
}
