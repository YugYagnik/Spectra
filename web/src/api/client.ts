/**
 * Typed client for the Spectra API.
 *
 * Every failure becomes an ApiError with a stable `code`, whether it came from
 * the backend's JSON error format ({"error": {status, code, message, details}}),
 * a non-JSON HTTP error, or a network failure. Internal details (stack traces)
 * are never shown: the backend does not send them, and unexpected bodies are
 * replaced by a generic message.
 */

import type {
  ApiErrorBody,
  Health,
  InspectionResponse,
  MatchResponse,
  MatchSettings,
  MethodsResponse,
  ReferencesResponse,
  UnitChoice,
} from "./types";

/**
 * Join the configured API origin with an "/api/..." path.
 *
 * Empty base (the default): same-origin requests, which work with the Vite dev
 * proxy and when FastAPI serves the built frontend. A base such as
 * "https://api.example.org" (trailing slashes ignored) targets a separately
 * hosted API, which must then list this site in SPECTRA_CORS_ORIGINS.
 */
export function apiUrl(path: string, base = ""): string {
  const origin = base.trim().replace(/\/+$/, "");
  return `${origin}${path.startsWith("/") ? path : `/${path}`}`;
}

const BASE_URL: string = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: string[];

  constructor(status: number, code: string, message: string, details: string[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function isErrorBody(body: unknown): body is ApiErrorBody {
  if (typeof body !== "object" || body === null || !("error" in body)) return false;
  const err = (body as { error: unknown }).error;
  return typeof err === "object" && err !== null && "code" in err && "message" in err;
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path, BASE_URL), init);
  } catch {
    throw new ApiError(0, "network_error",
      "Cannot reach the Spectra API. Check that the backend is running.");
  }
  const text = await response.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = null;
    }
  }
  if (!response.ok) {
    if (isErrorBody(body)) {
      const e = body.error;
      throw new ApiError(response.status, e.code, e.message,
        Array.isArray(e.details) ? e.details.map(String) : []);
    }
    throw new ApiError(response.status, "http_error",
      `The API request failed (HTTP ${response.status}).`);
  }
  if (body === null) {
    throw new ApiError(response.status, "invalid_response", "The API returned an unexpected response.");
  }
  return body as T;
}

// -- endpoints ------------------------------------------------------------------

export const getHealth = (signal?: AbortSignal) => request<Health>("/api/health", { signal });

export const getReferences = (signal?: AbortSignal) =>
  request<ReferencesResponse>("/api/v1/references", { signal });

export const getMethods = (signal?: AbortSignal) =>
  request<MethodsResponse>("/api/v1/methods", { signal });

function uploadForm(file: File, units: UnitChoice): FormData {
  const form = new FormData();
  form.append("file", file, file.name);
  if (units.wavelengthUnit) form.append("wavelength_unit", units.wavelengthUnit);
  if (units.reflectanceScale) form.append("reflectance_scale", units.reflectanceScale);
  return form;
}

export function inspectSpectrum(file: File, units: UnitChoice, signal?: AbortSignal) {
  return request<InspectionResponse>("/api/v1/spectra/inspect",
    { method: "POST", body: uploadForm(file, units), signal });
}

/** Form fields sent to POST /api/v1/spectra/match (exported for tests). */
export function matchForm(file: File, units: UnitChoice, consent: boolean,
                          s: MatchSettings): FormData {
  const form = uploadForm(file, units);
  form.append("resampling_consent", consent ? "true" : "false");
  form.append("method", s.method);
  if (s.restrictRange) {
    form.append("wavelength_min_nm", String(s.wavelengthMin));
    form.append("wavelength_max_nm", String(s.wavelengthMax));
  }
  form.append("continuum_removal", s.continuumRemoval ? "true" : "false");
  form.append("normalisation", s.normalisation);
  form.append("min_channels", String(s.minChannels));
  form.append("min_span_nm", String(s.minSpanNm));
  form.append("include_comparisons", "true");
  return form;
}

export function matchSpectrum(file: File, units: UnitChoice, consent: boolean,
                              settings: MatchSettings, signal?: AbortSignal) {
  return request<MatchResponse>("/api/v1/spectra/match",
    { method: "POST", body: matchForm(file, units, consent, settings), signal });
}
