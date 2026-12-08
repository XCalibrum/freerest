/** Podgląd koperty SOAP z pól JSON odpowiedzi (edytor endpointu SOAP). */

/** Podgląd odpowiedzi SOAP zbudowanej z pól JSON — ta sama zasada co `modules/soap.render_success` w backendzie. */
export function soapPreview(operation: string, json: string): string {
  let data: unknown;
  try {
    data = JSON.parse(json);
  } catch {
    return "Niepoprawny JSON.";
  }
  const esc = (v: string) => v.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const el = (tag: string, value: unknown, pad: string): string => {
    if (Array.isArray(value)) return value.map((v) => el(tag, v, pad)).join("");
    if (value && typeof value === "object")
      return `${pad}<ns:${tag}>\n${Object.entries(value).map(([k, v]) => el(k, v, `${pad}  `)).join("")}${pad}</ns:${tag}>\n`;
    return `${pad}<ns:${tag}>${esc(String(value))}</ns:${tag}>\n`;
  };
  const inner =
    data && typeof data === "object" && !Array.isArray(data)
      ? Object.entries(data).map(([k, v]) => el(k, v, "      ")).join("")
      : el("return", data, "      ");
  const op = operation || "operacja";
  return [
    '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" xmlns:ns="urn:freerest">',
    "  <soap:Body>",
    `    <ns:${op}Response>`,
    inner.trimEnd(),
    `    </ns:${op}Response>`,
    "  </soap:Body>",
    "</soap:Envelope>",
  ].join("\n");
}

/** Pola odpowiedzi (JSON) jako fragment XML do edycji: klucz to element, obiekt to element zagnieżdżony,
 * lista to powtórzony element. Odwrotność: `xmlToFields`. */
export function fieldsToXml(data: unknown): string {
  const esc = (v: string) => v.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const el = (tag: string, value: unknown, pad: string): string => {
    if (Array.isArray(value)) return value.map((v) => el(tag, v, pad)).join("");
    if (value && typeof value === "object") {
      const entries = Object.entries(value);
      if (entries.length === 0) return `${pad}<${tag}/>\n`;
      return `${pad}<${tag}>\n${entries.map(([k, v]) => el(k, v, `${pad}  `)).join("")}${pad}</${tag}>\n`;
    }
    return `${pad}<${tag}>${esc(value === null || value === undefined ? "" : String(value))}</${tag}>\n`;
  };
  if (data && typeof data === "object" && !Array.isArray(data))
    return Object.entries(data)
      .map(([k, v]) => el(k, v, ""))
      .join("")
      .trimEnd();
  return el("return", data, "").trimEnd();
}

/** Fragment XML (elementy odpowiedzi bez koperty) → pola JSON zapisywane w endpoincie.
 * Rzuca błąd, gdy XML jest niepoprawny. */
export function xmlToFields(xml: string): Record<string, unknown> {
  if (!xml.trim()) return {};
  const doc = new DOMParser().parseFromString(`<root>${xml}</root>`, "application/xml");
  if (doc.getElementsByTagName("parsererror").length > 0) throw new Error("bad xml");
  const read = (node: Element): unknown => {
    const children = Array.from(node.children);
    if (children.length === 0) return node.textContent ?? "";
    const out: Record<string, unknown> = {};
    for (const child of children) {
      const name = child.localName;
      const value = read(child);
      if (name in out) {
        const prev = out[name];
        out[name] = Array.isArray(prev) ? [...prev, value] : [prev, value];
      } else out[name] = value;
    }
    return out;
  };
  const root = read(doc.documentElement);
  return root && typeof root === "object" ? (root as Record<string, unknown>) : {};
}
