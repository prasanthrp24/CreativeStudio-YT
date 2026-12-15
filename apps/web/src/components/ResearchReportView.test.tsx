import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ResearchReport } from "../api/research";
import { finishedReport } from "../test/fakeApi";
import { ResearchReportView } from "./ResearchReportView";

const report = finishedReport as unknown as ResearchReport;

function titles(): string[] {
  return within(screen.getByRole("table"))
    .getAllByRole("link")
    .map((a) => a.textContent ?? "");
}

describe("ResearchReportView", () => {
  it("shows insights and sorts videos by views per day, then by total views", () => {
    render(<ResearchReportView report={report} onCancel={vi.fn()} onRegenerate={vi.fn()} />);
    expect(screen.getByText(/Practical beginner guides/)).toBeInTheDocument();
    expect(screen.getByText("apartment composting")).toBeInTheDocument();
    expect(screen.getByText("Compost on a balcony")).toBeInTheDocument();
    expect(screen.getByText(/101 quota units/)).toBeInTheDocument();
    expect(titles()).toEqual(["Rising star", "Old classic"]);

    fireEvent.change(screen.getByLabelText("Sort by"), { target: { value: "view_count" } });
    expect(titles()).toEqual(["Old classic", "Rising star"]);
  });

  it("regenerates insights on request", () => {
    const onRegenerate = vi.fn();
    render(<ResearchReportView report={report} onCancel={vi.fn()} onRegenerate={onRegenerate} />);
    fireEvent.click(screen.getByRole("button", { name: "Regenerate" }));
    expect(onRegenerate).toHaveBeenCalledWith("r1");
  });

  it("explains missing insights and offers to generate them", () => {
    const noInsights = {
      ...report,
      insights: null,
      insights_error: "local-text: cannot connect (make text-server)",
    };
    render(<ResearchReportView report={noInsights} onCancel={vi.fn()} onRegenerate={vi.fn()} />);
    expect(screen.getByText(/No insights: local-text: cannot connect/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Generate" })).toBeEnabled();
  });

  it("shows progress and cancel while running", () => {
    const onCancel = vi.fn();
    const running = { ...report, state: "running" as const, progress: 0.3, result: null };
    render(<ResearchReportView report={running} onCancel={onCancel} onRegenerate={vi.fn()} />);
    expect(screen.getByText("Researching…")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalledWith("r1");
  });

  it("shows the error of a failed run", () => {
    const failed = {
      ...report,
      state: "failed" as const,
      result: null,
      error: "youtube: 100 units needed, 0 of 10000 left today",
    };
    render(<ResearchReportView report={failed} onCancel={vi.fn()} onRegenerate={vi.fn()} />);
    expect(screen.getByText(/100 units needed/)).toBeInTheDocument();
  });
});
