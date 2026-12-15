import type { BackendHealthState } from "../hooks/useBackendHealth";
import type { HealthResponse } from "../api/health";

const DATABASE_LABELS = {
  ok: "Ready",
  outdated: "Needs migration",
  unavailable: "Unavailable",
} as const;

function degradedMessage(health: HealthResponse): string {
  if (!health.workspace_writable) {
    return "The API is running but cannot write to the workspace. Check the workspace folder and its permissions.";
  }
  if (health.database === "outdated") {
    return "The database needs updating. Run make migrate, then restart.";
  }
  if (health.database === "unavailable") {
    return "The API cannot open the database. Check the api log in the workspace logs folder.";
  }
  return "The API reports a problem. Check the api log in the workspace logs folder.";
}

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
          {state.health.database && (
            <>
              <dt>Database</dt>
              <dd>{DATABASE_LABELS[state.health.database]}</dd>
            </>
          )}
        </dl>
      )}

      {state.kind === "degraded" && (
        <p className="status__message">{degradedMessage(state.health)}</p>
      )}

      {state.kind === "error" && (
        <p className="status__message">
          {state.message}. Is the API running? Start everything with <code>make dev</code>, or check
          with <code>make status</code>.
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
