import { describe, expect, it, vi } from "vitest";

import { getApiHealth } from "./api-health";

describe("getApiHealth", () => {
  it("reports reachable when the API returns 200", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: true,
        status: 200,
        json: async () => ({ status: "ok" }),
      })),
    );
    await expect(getApiHealth("http://api:8000")).resolves.toEqual({
      reachable: true,
      status: "ok",
    });
    vi.unstubAllGlobals();
  });

  it("reports unreachable when fetch throws", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new Error("fetch failed");
      }),
    );
    const result = await getApiHealth("http://api:8000");
    expect(result.reachable).toBe(false);
    vi.unstubAllGlobals();
  });

  it("reports unreachable on a non-2xx response", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({ ok: false, status: 503, json: async () => ({}) })),
    );
    await expect(getApiHealth("http://api:8000")).resolves.toEqual({
      reachable: false,
      error: "API responded with HTTP 503",
    });
    vi.unstubAllGlobals();
  });
});
