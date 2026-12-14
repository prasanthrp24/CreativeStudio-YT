import { describe, expect, it, vi } from "vitest";
import { fetchHealth, isHealthResponse, type HealthResponse } from "./health";

const ok: HealthResponse = {
  status: "ok",
  service: "api",
  version: "0.1.0",
  environment: "development",
  workspace_writable: true,
};

function mockFetch(body: unknown, status = 200) {
  return vi
    .spyOn(globalThis, "fetch")
    .mockResolvedValue(
      new Response(typeof body === "string" ? body : JSON.stringify(body), { status }),
    );
}

describe("isHealthResponse", () => {
  it("accepts a valid report", () => {
    expect(isHealthResponse(ok)).toBe(true);
  });

  it.each([null, "ok", {}, { ...ok, status: "fine" }, { ...ok, workspace_writable: "yes" }])(
    "rejects %j",
    (value) => {
      expect(isHealthResponse(value)).toBe(false);
    },
  );
});

describe("fetchHealth", () => {
  it("requests /api/health and returns the report", async () => {
    const spy = mockFetch(ok);
    await expect(fetchHealth()).resolves.toEqual(ok);
    expect(spy).toHaveBeenCalledWith("/api/health", expect.any(Object));
  });

  it("returns a degraded report served with HTTP 503", async () => {
    const degraded = { ...ok, status: "degraded", workspace_writable: false };
    mockFetch(degraded, 503);
    await expect(fetchHealth()).resolves.toEqual(degraded);
  });

  it("rejects a non-JSON response", async () => {
    mockFetch("<html>Bad Gateway</html>", 502);
    await expect(fetchHealth()).rejects.toThrow("Unexpected response from backend (HTTP 502)");
  });

  it("propagates network errors", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(fetchHealth()).rejects.toThrow("Failed to fetch");
  });
});
