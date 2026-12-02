import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";

import { AppRoutes } from "../App";
import { HEALTH } from "./fixtures";

export function renderApp(route = "/") {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <AppRoutes />
    </MemoryRouter>,
  );
}

type Handler = (init?: RequestInit) => { status?: number; body: unknown } | Promise<{ status?: number; body: unknown }>;

/**
 * Replace fetch with handlers keyed by "METHOD path". Unmatched requests fail
 * the test loudly. /api/health is answered by default (the sidebar calls it).
 */
export function mockApi(handlers: Record<string, Handler>) {
  const calls: { key: string; init?: RequestInit }[] = [];
  const all: Record<string, Handler> = { "GET /api/health": () => ({ body: HEALTH }), ...handlers };
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.pathname : input.url;
    const key = `${(init?.method ?? "GET").toUpperCase()} ${url}`;
    calls.push({ key, init });
    const handler = all[key];
    if (!handler) throw new Error(`Unexpected request in test: ${key}`);
    const { status = 200, body } = await handler(init);
    return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { fetchMock, calls };
}

export function apiError(status: number, code: string, message: string, details: string[] = []) {
  return { status, body: { error: { status, code, message, details } } };
}

export function csvFile(text: string, name = "spectrum.csv") {
  return new File([text], name, { type: "text/csv" });
}
