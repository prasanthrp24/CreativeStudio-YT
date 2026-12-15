import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { HealthResponse } from "../api/health";
import { BackendStatus } from "./BackendStatus";

const health: HealthResponse = {
  status: "ok",
  service: "api",
  version: "0.1.0",
  environment: "development",
  workspace_writable: true,
};

describe("BackendStatus", () => {
  it("shows a loading state without a retry button", () => {
    render(<BackendStatus state={{ kind: "loading" }} onRetry={vi.fn()} />);
    expect(screen.getByRole("status")).toHaveTextContent("Checking backend");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("shows connection details when connected", () => {
    render(<BackendStatus state={{ kind: "connected", health }} onRetry={vi.fn()} />);
    expect(screen.getByRole("status")).toHaveTextContent("Backend connected");
    expect(screen.getByText("0.1.0")).toBeInTheDocument();
    expect(screen.getByText("Writable")).toBeInTheDocument();
  });

  it("explains a degraded backend", () => {
    const degraded = { ...health, status: "degraded" as const, workspace_writable: false };
    render(<BackendStatus state={{ kind: "degraded", health: degraded }} onRetry={vi.fn()} />);
    expect(screen.getByRole("status")).toHaveTextContent("Backend degraded");
    expect(screen.getByText("Not writable")).toBeInTheDocument();
    expect(screen.getByText(/cannot write to the workspace/)).toBeInTheDocument();
  });

  it("explains a database that needs migrating", () => {
    const outdated = { ...health, status: "degraded" as const, database: "outdated" as const };
    render(<BackendStatus state={{ kind: "degraded", health: outdated }} onRetry={vi.fn()} />);
    expect(screen.getByText("Needs migration")).toBeInTheDocument();
    expect(screen.getByText(/make migrate/)).toBeInTheDocument();
  });

  it("shows the error and calls onRetry", () => {
    const onRetry = vi.fn();
    render(
      <BackendStatus state={{ kind: "error", message: "Failed to fetch" }} onRetry={onRetry} />,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Backend unreachable");
    expect(screen.getByText(/Failed to fetch/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Check again" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });
});
