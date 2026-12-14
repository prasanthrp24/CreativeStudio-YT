import { useCallback, useEffect, useState } from "react";
import { fetchHealth, type HealthResponse } from "../api/health";

export type BackendHealthState =
  | { kind: "loading" }
  | { kind: "connected"; health: HealthResponse }
  | { kind: "degraded"; health: HealthResponse }
  | { kind: "error"; message: string };

export const DEFAULT_POLL_INTERVAL_MS = 15_000;

/** Polls the backend health endpoint and exposes a manual refresh. */
export function useBackendHealth(pollIntervalMs: number = DEFAULT_POLL_INTERVAL_MS): {
  state: BackendHealthState;
  refresh: () => void;
} {
  const [state, setState] = useState<BackendHealthState>({ kind: "loading" });
  const [refreshToken, setRefreshToken] = useState(0);

  useEffect(() => {
    let controller: AbortController | undefined;

    const check = async (): Promise<void> => {
      controller?.abort();
      const current = new AbortController();
      controller = current;
      try {
        const health = await fetchHealth(current.signal);
        if (current.signal.aborted) return;
        setState(
          health.status === "ok" ? { kind: "connected", health } : { kind: "degraded", health },
        );
      } catch (error: unknown) {
        if (current.signal.aborted) return;
        const message = error instanceof Error ? error.message : "Unknown error";
        setState({ kind: "error", message });
      }
    };

    void check();
    const timer = window.setInterval(() => void check(), pollIntervalMs);
    return () => {
      window.clearInterval(timer);
      controller?.abort();
    };
  }, [pollIntervalMs, refreshToken]);

  const refresh = useCallback(() => {
    setState({ kind: "loading" });
    setRefreshToken((n) => n + 1);
  }, []);

  return { state, refresh };
}
