import { useEffect, useState } from "react";

import { ApiError, getHealth } from "../../api/client";
import type { Health } from "../../api/types";

type State = { kind: "checking" } | { kind: "ok"; health: Health } | { kind: "error"; message: string };

/** Connection status for the FastAPI backend, shown in the sidebar. */
export function ApiStatus() {
  const [state, setState] = useState<State>({ kind: "checking" });

  useEffect(() => {
    const controller = new AbortController();
    getHealth(controller.signal)
      .then((health) => setState({ kind: "ok", health }))
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setState({ kind: "error", message: err instanceof ApiError ? err.message : "API unavailable." });
      });
    return () => controller.abort();
  }, []);

  if (state.kind === "checking") {
    return <div className="api-status" data-state="checking" role="status"><span className="dot" />Checking API…</div>;
  }
  if (state.kind === "error") {
    return (
      <div className="api-status" data-state="error" role="status">
        <span className="dot" />
        <span>API unavailable. Spectrum analysis and the reference library need the backend.</span>
      </div>
    );
  }
  return (
    <div className="api-status" data-state="ok" role="status">
      <span className="dot" />
      <span>
        API connected
        <br />
        Reference archive {state.health.reference_library.installed ? "installed" : "not installed"}
      </span>
    </div>
  );
}
