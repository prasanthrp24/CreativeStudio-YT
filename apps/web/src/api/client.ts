import { API_BASE_URL } from "./health";

/** An HTTP error with the API's own explanation (FastAPI "detail"). */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function detailMessage(body: unknown, status: number): string {
  if (typeof body === "object" && body !== null && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      // Validation errors: [{loc: [...], msg: "..."}]
      const messages = detail
        .map((item: unknown) => {
          if (typeof item !== "object" || item === null) return null;
          const { loc, msg } = item as { loc?: unknown; msg?: unknown };
          const field = Array.isArray(loc) ? loc.slice(1).join(".") : "";
          return typeof msg === "string" ? (field ? `${field}: ${msg}` : msg) : null;
        })
        .filter((m): m is string => m !== null);
      if (messages.length > 0) return messages.join("; ");
    }
  }
  return `Request failed (HTTP ${status})`;
}

export async function apiRequest<T>(
  path: string,
  options: { method?: "GET" | "POST"; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const init: RequestInit = {
    method: options.method ?? "GET",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
  };
  if (options.body !== undefined) init.body = JSON.stringify(options.body);
  if (options.signal) init.signal = options.signal;
  const response = await fetch(`${API_BASE_URL}${path}`, init);
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, detailMessage(body, response.status));
  if (body === null) throw new ApiError(response.status, "Empty response from the API");
  return body as T;
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Unknown error";
}
