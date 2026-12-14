import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { App } from "./App";

const healthy = {
  status: "ok",
  service: "api",
  version: "0.1.0",
  environment: "development",
  workspace_writable: true,
};

describe("App", () => {
  it("renders the landing page and reports a connected backend", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(healthy)));
    render(<App />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Research. Create.");
    expect(await screen.findByText("Backend connected")).toBeInTheDocument();
  });

  it("reports an unreachable backend and recovers on retry", async () => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValue(new Response(JSON.stringify(healthy)));
    render(<App />);
    expect(await screen.findByText("Backend unreachable")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Check again" }));
    expect(await screen.findByText("Backend connected")).toBeInTheDocument();
    expect(fetchSpy).toHaveBeenCalledTimes(2);
  });
});
