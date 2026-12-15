import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { finishedReport, json, mockApi, project, readyStatus } from "../test/fakeApi";
import { ResearchPage } from "./ResearchPage";

describe("ResearchPage", () => {
  it("loads the project's research and starts a new run", async () => {
    let posted: unknown = null;
    const running = {
      ...finishedReport,
      id: "r2",
      state: "running",
      progress: 0.3,
      result: null,
      insights: null,
      request: { query: "worm bins" },
    };
    let reports: unknown[] = [finishedReport];
    mockApi({
      "GET /projects": { items: [project] },
      "GET /research/status": readyStatus,
      "GET /projects/p1/research": () => ({ items: reports }),
      "POST /projects/p1/research": (init?: RequestInit) => {
        posted = JSON.parse(String(init?.body));
        reports = [running, finishedReport];
        return json(
          { id: "r2", type: "research.youtube", state: "queued", progress: 0, error: null },
          202,
        );
      },
    });

    render(<ResearchPage pollIntervalMs={60_000} />);
    expect(await screen.findByText(/Practical beginner guides/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Topic"), { target: { value: "worm bins" } });
    fireEvent.click(screen.getByRole("button", { name: "Research" }));

    expect(await screen.findByText("Researching…")).toBeInTheDocument();
    expect(posted).toMatchObject({ query: "worm bins", summarize: true });
    expect(screen.getByRole("navigation", { name: "Earlier research" })).toBeInTheDocument();
  });

  it("asks for a project when there is none", async () => {
    mockApi({ "GET /projects": { items: [] }, "GET /research/status": readyStatus });
    render(<ResearchPage />);
    expect(await screen.findByText(/No projects yet/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Topic")).not.toBeInTheDocument();
  });

  it("reports an unreachable project list", async () => {
    mockApi({
      "GET /projects": json({ detail: "Database is locked" }, 500),
      "GET /research/status": readyStatus,
    });
    render(<ResearchPage />);
    expect(await screen.findByText("Database is locked")).toBeInTheDocument();
  });
});
