import { describe, expect, it } from "vitest";
import { json, mockApi } from "../test/fakeApi";
import { ApiError, apiRequest } from "./client";

describe("apiRequest", () => {
  it("uses the API's detail message", async () => {
    mockApi({ "GET /x": json({ detail: "Project not found" }, 404) });
    await expect(apiRequest("/x")).rejects.toEqual(new ApiError(404, "Project not found"));
  });

  it("joins validation errors with their fields", async () => {
    const detail = [{ loc: ["body", "query"], msg: "String should have at least 2 characters" }];
    mockApi({ "POST /x": json({ detail }, 422) });
    await expect(apiRequest("/x", { method: "POST", body: {} })).rejects.toThrow(
      "query: String should have at least 2 characters",
    );
  });

  it("falls back to the status code", async () => {
    mockApi({ "GET /x": new Response("oops", { status: 502 }) });
    await expect(apiRequest("/x")).rejects.toThrow("Request failed (HTTP 502)");
  });
});
