import { afterEach, describe, expect, it, vi } from "vitest";
import { rawCall } from "./api";

describe("rawCall", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("pomija ciało przy GET i HEAD, a przy POST wysyła JSON", async () => {
    const fetchMock = vi.fn(async () => new Response("[]", { status: 200, headers: { "content-type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    const got = await rawCall("/mock/s/x/pets", { method: "GET", json: { name: "Rex" } });
    expect(got.status).toBe(200);
    await rawCall("/mock/s/x/pets", { method: "head", json: { name: "Rex" } });
    await rawCall("/mock/s/x/pets", { method: "POST", json: { name: "Rex" } });
    const inits = fetchMock.mock.calls.map((c) => (c as unknown as [string, RequestInit])[1]);
    expect(inits[0].body).toBeUndefined();
    expect(inits[1].body).toBeUndefined();
    expect(inits[2].body).toBe('{"name":"Rex"}');
  });
});
