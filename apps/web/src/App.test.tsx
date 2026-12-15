import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { App } from "./App";
import { healthy, mockApi, project, readyStatus } from "./test/fakeApi";

const apiRoutes = {
  "GET /health": healthy,
  "GET /projects": { items: [project] },
  "GET /research/status": readyStatus,
  "GET /projects/p1/research": { items: [] },
};

describe("App", () => {
  it("renders the landing page and reports a connected backend", async () => {
    mockApi(apiRoutes);
    render(<App />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Research. Create.");
    expect(await screen.findByText("Backend connected")).toBeInTheDocument();
    expect(await screen.findByLabelText("Topic")).toBeInTheDocument();
  });

  it("reports an unreachable backend and recovers on retry", async () => {
    const fetchSpy = mockApi(apiRoutes).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    render(<App />);
    expect(await screen.findByText("Backend unreachable")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Check again" }));
    expect(await screen.findByText("Backend connected")).toBeInTheDocument();
    const healthCalls = fetchSpy.mock.calls.filter(([url]) => String(url).endsWith("/health"));
    expect(healthCalls).toHaveLength(2);
  });
});
