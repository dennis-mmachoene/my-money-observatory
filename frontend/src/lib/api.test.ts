import { describe, expect, it, vi } from "vitest";
import { mockApi } from "../test/utils";
import { api, ApiError, qs } from "./api";

const token = vi.hoisted(() => ({ value: null as string | null }));
vi.mock("./supabase", () => ({ supabase: null, accessToken: async () => token.value }));

describe("api client", () => {
  it("sends the sign-in token when there is one", async () => {
    token.value = "tok-123";
    const fetch = mockApi();
    await api("/account");
    const headers = new Headers(fetch.mock.calls[0]![1]!.headers);
    expect(headers.get("Authorization")).toBe("Bearer tok-123");
  });

  it("sends no token in local mode", async () => {
    token.value = null;
    const fetch = mockApi();
    await api("/account");
    expect(new Headers(fetch.mock.calls[0]![1]!.headers).has("Authorization")).toBe(false);
  });

  it("turns error replies into readable messages", async () => {
    mockApi({ "GET /api/v1/x": { status: 400, body: { detail: "Period end is before its start" } } });
    await expect(api("/x")).rejects.toThrow("Period end is before its start");

    mockApi({ "GET /api/v1/y": { status: 422, body: { detail: [{ field: "query.days", problem: "too small" }] } } });
    await expect(api("/y")).rejects.toThrow("query.days: too small");

    mockApi({ "GET /api/v1/z": { status: 429, body: { detail: "Too many requests. Try again in 30 seconds." }, headers: { "Retry-After": "30" } } });
    const err = (await api("/z").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(429);
    expect(err.retryAfter).toBe(30);
  });

  it("explains a network failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(api("/account")).rejects.toThrow("Cannot reach the server");
  });

  it("builds query strings without empty values", () => {
    expect(qs({ a: 1, b: "", c: undefined, d: null, e: false })).toBe("?a=1&e=false");
    expect(qs({})).toBe("");
  });
});
