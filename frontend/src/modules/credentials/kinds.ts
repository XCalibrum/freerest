/** Rodzaje poświadczeń (zgodne z backendem R17 `KINDS`): ludzkie etykiety pól i podział sekret/meta. */

export type CredentialKind = "api_key" | "bearer" | "basic" | "oauth2_client_credentials" | "oauth2_jwt";

export type KindInfo = {
  kind: CredentialKind;
  secret_fields: string[];
  meta_required: string[];
  meta_optional: string[];
};

export type Credential = {
  id: string;
  name: string;
  kind: CredentialKind;
  description: string;
  folder: string;
  meta: Record<string, string>;
  has_secret: boolean;
  created_at: string | null;
  rotated_at: string | null;
  used_by?: string[];
};

export const KIND_ORDER: CredentialKind[] = ["bearer", "basic", "api_key", "oauth2_client_credentials", "oauth2_jwt"];

/** Pola, których wartość ukrywamy przy wpisywaniu (typ password). */
export const HIDDEN_FIELDS = new Set(["value", "token", "password", "client_secret"]);
/** Pola wielowierszowe (klucz PEM). */
export const MULTILINE_FIELDS = new Set(["private_key"]);
/** Pola meta z wyborem z listy: pierwsza wartość jest domyślna. */
export const CHOICES: Record<string, string[]> = {
  location: ["header", "query"],
  grant: ["client_assertion", "jwt_bearer"],
  algorithm: ["RS256", "PS256", "ES256"],
};

/** Opis rodzaju, gdy API jeszcze nie odpowiedziało (ten sam kształt co `GET /api/credentials/kinds`). */
export const FALLBACK_KINDS: KindInfo[] = [
  { kind: "api_key", secret_fields: ["value"], meta_required: [], meta_optional: ["location", "name"] },
  { kind: "bearer", secret_fields: ["token"], meta_required: [], meta_optional: [] },
  { kind: "basic", secret_fields: ["password", "username"], meta_required: [], meta_optional: [] },
  {
    kind: "oauth2_client_credentials",
    secret_fields: ["client_id", "client_secret"],
    meta_required: ["token_url"],
    meta_optional: ["audience", "scope"],
  },
  {
    kind: "oauth2_jwt",
    secret_fields: ["client_id", "private_key"],
    meta_required: ["token_url"],
    meta_optional: ["algorithm", "audience", "grant", "key_id", "scope", "subject"],
  },
];

/** Wartości formularza rozdzielone na sekret i meta (puste pola pomijamy). */
export function toPayload(info: KindInfo, values: Record<string, string>) {
  const secret: Record<string, string> = {};
  const meta: Record<string, string> = {};
  for (const f of info.secret_fields) if (values[f]) secret[f] = values[f]!;
  for (const f of [...info.meta_required, ...info.meta_optional]) {
    const v = (values[f] ?? "").trim();
    if (v) meta[f] = v;
  }
  return { secret, meta };
}
