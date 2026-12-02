import type { ReactNode } from "react";

import { ApiError } from "../../api/client";

type Tone = "info" | "success" | "warning" | "error";

export function Alert({ tone = "info", title, children }: { tone?: Tone; title?: string; children?: ReactNode }) {
  const cls = tone === "info" ? "alert" : `alert alert-${tone}`;
  const role = tone === "error" ? "alert" : "status";
  return (
    <div className={cls} role={role}>
      {title && <p className="alert-title">{title}</p>}
      {children}
    </div>
  );
}

/** A list of messages from the backend, shown in one alert (nothing if empty). */
export function MessageList({ tone, title, items }: { tone: Tone; title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <Alert tone={tone} title={title}>
      {items.length === 1 ? <p>{items[0]}</p> : (
        <ul>{items.map((m) => <li key={m}>{m}</li>)}</ul>
      )}
    </Alert>
  );
}

export function Spinner({ label }: { label: string }) {
  return <span className="spinner" role="status">{label}</span>;
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      {children}
    </div>
  );
}

const ERROR_TITLES: Record<string, string> = {
  network_error: "The Spectra API could not be reached",
  resampling_consent_required: "Resampling has not been approved",
  resampling_blocked: "Resampling is not possible for this spectrum",
  reference_library_unavailable: "Reference library unavailable",
  units_required: "Units must be chosen",
  invalid_input: "The spectrum cannot be used as it is",
  invalid_match_configuration: "These settings cannot be used",
  unsupported_file_type: "Unsupported file",
  file_too_large: "File too large",
  request_validation_error: "The request was incomplete",
  internal_error: "The server encountered an unexpected error",
};

/** Consistent presentation of any API error (never shows stack traces). */
export function ApiErrorAlert({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const api = error instanceof ApiError ? error : null;
  const title = (api && ERROR_TITLES[api.code]) || "The request failed";
  const message = api ? api.message : "An unexpected error occurred.";
  return (
    <Alert tone="error" title={title}>
      <p>{message}</p>
      {api && api.details.length > 0 && api.code !== "internal_error" && (
        <ul>{api.details.map((d) => <li key={d}>{d}</li>)}</ul>
      )}
      {onRetry && (
        <button type="button" className="btn btn-secondary btn-small" onClick={onRetry}>Try again</button>
      )}
    </Alert>
  );
}
