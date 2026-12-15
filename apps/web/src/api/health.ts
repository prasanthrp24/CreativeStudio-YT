export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  version: string;
  environment: string;
  workspace_writable: boolean;
  /** Since CS-004. Optional so an older API still counts as a valid report. */
  database?: "ok" | "outdated" | "unavailable";
}

export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? "/api";

export function isHealthResponse(value: unknown): value is HealthResponse {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    (v.status === "ok" || v.status === "degraded") &&
    typeof v.service === "string" &&
    typeof v.version === "string" &&
    typeof v.environment === "string" &&
    typeof v.workspace_writable === "boolean"
  );
}

/**
 * Fetch the backend health report. A degraded backend (HTTP 503) still
 * returns a valid report; anything else that is not a report is an error.
 */
export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${API_BASE_URL}/health`, {
    headers: { Accept: "application/json" },
    ...(signal ? { signal } : {}),
  });
  const body: unknown = await response.json().catch(() => null);
  if (!isHealthResponse(body)) {
    throw new Error(`Unexpected response from backend (HTTP ${response.status})`);
  }
  return body;
}
