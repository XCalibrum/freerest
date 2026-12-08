/** Wczytanie łącznika i zapis zmian (PATCH) wspólne dla ekranów łącznika, operacji i połączenia. */

import { useEffect, useState } from "react";
import { api, apiMessage } from "../../shared/api";
import type { Connector, Contract, Route, Service } from "./types";

export function useConnector(slug: string) {
  const [conn, setConn] = useState<Connector | null>(null);
  const [contract, setContract] = useState<Contract | null>(null);
  const [error, setError] = useState("");
  const loadContract = () =>
    void api<Contract>(`/api/connectors/${slug}/contract`)
      .then(setContract)
      .catch(() => setContract(null));
  useEffect(() => {
    void api<Connector>(`/api/connectors/${slug}`)
      .then((c) => {
        setConn(c);
        setError("");
      })
      .catch((e: unknown) => setError(apiMessage(e)));
    loadContract();
  }, [slug]);

  /** PATCH łącznika. Zwraca komunikat błędu (pusty = zapisane), żeby ekran pokazał go przy polach. */
  const patch = async (body: Record<string, unknown>): Promise<string> => {
    try {
      setConn(await api<Connector>(`/api/connectors/${slug}`, { method: "PATCH", json: body }));
      loadContract();
      return "";
    } catch (e) {
      return apiMessage(e);
    }
  };
  const saveServices = (side: "exposed" | "target", services: Service[]) =>
    patch(side === "exposed" ? { exposed: { services } } : { target: { ...conn?.target, services } });
  const saveRoutes = (routes: Route[]) => patch({ routes });
  return { conn, contract, error, setError, patch, saveServices, saveRoutes };
}

export function parseJson(text: string): { ok: true; value: unknown } | { ok: false } {
  if (!text.trim()) return { ok: true, value: null };
  try {
    return { ok: true, value: JSON.parse(text) as unknown };
  } catch {
    return { ok: false };
  }
}

export function jsonText(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "object" && Object.keys(value).length === 0) return "";
  return JSON.stringify(value, null, 2);
}
