import { afterEach, describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import { Tester } from "./tester";
import { renderApp } from "../../test/utils";
import { setLang } from "../../shared/i18n";
import type { Endpoint, Service } from ".";

const SERVICE = { id: "sv1", slug: "kyc", type: "rest" } as Service;
const GET = { id: "e1", method: "GET", path: "/verifications/{id}", spec: {} } as Endpoint;

describe("Tester", () => {
  afterEach(() => setLang("pl"));

  it("pole parametru ścieżki ma etykietę w języku interfejsu", async () => {
    renderApp(<Tester sysSlug="kyc" svcSlug="kyc" service={SERVICE} endpoints={[GET]} />);
    expect(await screen.findByRole("textbox", { name: "Parametr id" })).toBeInTheDocument();
  });

  it("po angielsku: Parameter", async () => {
    setLang("en");
    renderApp(<Tester sysSlug="kyc" svcSlug="kyc" service={SERVICE} endpoints={[GET]} />);
    expect(await screen.findByRole("textbox", { name: "Parameter id" })).toBeInTheDocument();
  });
});
