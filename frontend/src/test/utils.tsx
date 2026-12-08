/** Test helpers: render with all providers, and a fake API that answers from recorded fixtures. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { AuthProvider } from "../lib/auth";

import account from "./fixtures/account.json";
import anomalies from "./fixtures/anomalies.json";
import audit from "./fixtures/audit.json";
import behaviour from "./fixtures/behaviour.json";
import categories from "./fixtures/categories.json";
import clusters from "./fixtures/clusters.json";
import compare from "./fixtures/compare.json";
import forecast from "./fixtures/forecast.json";
import imports from "./fixtures/imports.json";
import mltrends from "./fixtures/mltrends.json";
import monthly from "./fixtures/monthly.json";
import overview from "./fixtures/overview.json";
import recurring from "./fixtures/recurring.json";
import status from "./fixtures/status.json";
import transactions from "./fixtures/transactions.json";
import txdetail from "./fixtures/txdetail.json";

export const fixtures = {
  account,
  anomalies,
  audit,
  behaviour,
  categories,
  clusters,
  compare,
  forecast,
  imports,
  mltrends,
  monthly,
  overview,
  recurring,
  status,
  transactions,
  txdetail,
};

type Handler = (url: URL, init: RequestInit) => unknown;

const ROUTES: [RegExp, Handler][] = [
  [/^\/api\/v1\/analytics\/overview$/, () => overview],
  [/^\/api\/v1\/analytics\/monthly$/, () => monthly],
  [/^\/api\/v1\/analytics\/categories$/, () => categories],
  [/^\/api\/v1\/analytics\/behaviour$/, () => behaviour],
  [/^\/api\/v1\/analytics\/compare$/, () => compare],
  [/^\/api\/v1\/ml\/anomalies$/, () => anomalies],
  [/^\/api\/v1\/ml\/recurring$/, () => recurring],
  [/^\/api\/v1\/ml\/forecast$/, () => forecast],
  [/^\/api\/v1\/ml\/clusters$/, () => clusters],
  [/^\/api\/v1\/ml\/trends$/, () => mltrends],
  [/^\/api\/v1\/ml\/status$/, () => status],
  [/^\/api\/v1\/transactions$/, () => transactions],
  [/^\/api\/v1\/transactions\/[^/]+$/, () => txdetail],
  [/^\/api\/v1\/imports$/, () => imports],
  [/^\/api\/v1\/account$/, () => account],
  [/^\/api\/v1\/account\/audit$/, () => audit],
  [/^\/api\/v1\/rules$/, () => ({ rules: [], explanation: "" })],
  [/^\/api\/v1\/analyst\/status$/, () => ({ configured: true, model: "claude-sonnet-5-5", daily_allowance_used_pct: 0, disclaimer: "Educational analysis of your own data." })],
  [/^\/api\/v1\/analyst\/conversations$/, () => ({ conversations: [] })],
  [/^\/api\/v1\/analyst\/goals$/, () => ({ goals: [] })],
  [/^\/api\/v1\/analytics\/briefing$/, () => ({ as_of: null, items: [], disclaimer: "" })],
];

function json(body: unknown, status = 200, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });
}

/**
 * Replace fetch. `overrides` win over the fixture routes and match "METHOD /path" (path without query),
 * e.g. { "PATCH /api/v1/transactions/abc": (url, init) => ({...}) }.
 */
export function mockApi(overrides: Record<string, Handler | { status: number; body: unknown; headers?: Record<string, string> }> = {}) {
  const fn = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = new URL(String(input), "http://localhost");
    const method = (init.method ?? "GET").toUpperCase();
    const override = overrides[`${method} ${url.pathname}`];
    if (override) {
      if (typeof override === "function") {
        const out = override(url, init);
        return out instanceof Response ? out : json(out);
      }
      return json(override.body, override.status, override.headers);
    }
    if (method === "GET") {
      for (const [re, handler] of ROUTES) if (re.test(url.pathname)) return json(handler(url, init));
    }
    return json({ detail: `No mock for ${method} ${url.pathname}` }, 404);
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

/** Calls made to the fake API, as "METHOD /path?query". */
export function calls(fn: ReturnType<typeof mockApi>): string[] {
  return fn.mock.calls.map(([input, init]) => {
    const url = new URL(String(input), "http://localhost");
    return `${(init?.method ?? "GET").toUpperCase()} ${url.pathname}${url.search}`;
  });
}

export function renderApp(ui: ReactElement, route = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <AuthProvider client={null}>
        <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

/** A server-sent event stream, as the analyst's /ask/stream sends it. */
export function sse(events: [string, unknown][]): Response {
  const text = events.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join("");
  const bytes = new TextEncoder().encode(text);
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      // Two pieces that split an event in the middle, like a real network can.
      const cut = Math.floor(bytes.length / 2);
      controller.enqueue(bytes.slice(0, cut));
      controller.enqueue(bytes.slice(cut));
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}
