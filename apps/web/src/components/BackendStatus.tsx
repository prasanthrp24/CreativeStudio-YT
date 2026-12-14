import type { BackendHealthState } from "../hooks/useBackendHealth";

interface BackendStatusProps {
  state: BackendHealthState;
  onRetry: () => void;
}

const LABELS: Record<BackendHealthState["kind"], string> = {
  loading: "Checking backend…",
  connected: "Backend connected",
  degraded: "Backend degraded",
  error: "Backend unreachable",
};

/** Presentational card showing backend connectivity. */
export function BackendStatus({ state, onRetry }: BackendStatusProps) {
  return (
    <section className={`status status--${state.kind}`} aria-labelledby="backend-status-title">
      <div className="status__header">
        <span className="status__dot" aria-hidden="true" />
        <h2 id="backend-status-title" role="status" aria-live="polite">
          {LABELS[state.kind]}
        </h2>
      </div>

      {(state.kind === "connected" || state.kind === "degraded") && (
        <dl className="status__details">
          <dt>Version</dt>
          <dd>{state.health.version}</dd>
          <dt>Environment</dt>
          <dd>{state.health.environment}</dd>
          <dt>Workspace</dt>
          <dd>{state.health.workspace_writable ? "Writable" : "Not writable"}</dd>
        </dl>
      )}

      {state.kind === "degraded" && (
        <p className="status__message">
          The API is running but cannot write to the workspace. Check the workspace folder and its
          permissions.
        </p>
      )}

      {state.kind === "error" && (
        <p className="status__message">
          {state.message}. Is the API container running? Try <code>docker compose ps</code>.
        </p>
      )}

      {state.kind !== "loading" && (
        <button type="button" className="status__retry" onClick={onRetry}>
          Check again
        </button>
      )}
    </section>
  );
}
