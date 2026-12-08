import { describe, expect, it } from "vitest";
import { fieldsToXml, xmlToFields } from "./soap-preview";

describe("odpowiedź SOAP jako XML", () => {
  it("zamienia pola na XML i z powrotem (zagnieżdżenie, powtórzony element, binding)", () => {
    const fields = { id: "{{record.id}}", klient: { imie: "Anna" }, pozycja: ["a", "b"] };
    const xml = fieldsToXml(fields);
    expect(xml).toContain("<id>{{record.id}}</id>");
    expect(xml).toContain("<pozycja>a</pozycja>\n<pozycja>b</pozycja>");
    expect(xmlToFields(xml)).toEqual(fields);
  });

  it("odrzuca niepoprawny XML", () => {
    expect(() => xmlToFields("<a><b></a>")).toThrow();
    expect(xmlToFields("")).toEqual({});
  });
});
