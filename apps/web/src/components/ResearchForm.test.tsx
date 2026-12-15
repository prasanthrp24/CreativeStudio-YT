import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ResearchStatus } from "../api/research";
import { readyStatus } from "../test/fakeApi";
import { ResearchForm } from "./ResearchForm";

const ready = readyStatus as ResearchStatus;

describe("ResearchForm", () => {
  it("sends the chosen options", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<ResearchForm status={ready} statusError={null} busy={false} onSubmit={onSubmit} />);
    const button = screen.getByRole("button", { name: "Research" });
    expect(button).toBeDisabled(); // empty topic

    fireEvent.change(screen.getByLabelText("Topic"), { target: { value: "  compost bins " } });
    fireEvent.change(screen.getByLabelText("Uploaded"), { target: { value: "90" } });
    fireEvent.change(screen.getByLabelText("Region"), { target: { value: "IN" } });
    fireEvent.click(button);

    expect(onSubmit).toHaveBeenCalledWith({
      query: "compost bins",
      max_results: 25,
      order: "relevance",
      published_within_days: 90,
      region_code: "IN",
      summarize: true,
    });
    expect(screen.getByText(/101 of 10,000 used/)).toBeInTheDocument();
  });

  it("explains how to set up YouTube and stays disabled", () => {
    const status = {
      ...ready,
      youtube: "not_configured" as const,
      youtube_message: "YouTube: set CS_YOUTUBE_API_KEY in .env",
    };
    render(<ResearchForm status={status} statusError={null} busy={false} onSubmit={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Topic"), { target: { value: "compost" } });
    expect(screen.getByText(/set CS_YOUTUBE_API_KEY/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Research" })).toBeDisabled();
  });

  it("blocks a search when the daily quota is nearly used", () => {
    const status = { ...ready, quota_used_today: 9950 };
    render(<ResearchForm status={status} statusError={null} busy={false} onSubmit={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Topic"), { target: { value: "compost" } });
    expect(screen.getByText(/Not enough YouTube quota/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Research" })).toBeDisabled();
  });

  it("shows an API error from submit", async () => {
    const onSubmit = vi.fn().mockRejectedValue(new Error("YouTube: external providers are off"));
    render(<ResearchForm status={ready} statusError={null} busy={false} onSubmit={onSubmit} />);
    fireEvent.change(screen.getByLabelText("Topic"), { target: { value: "compost" } });
    fireEvent.click(screen.getByRole("button", { name: "Research" }));
    expect(await screen.findByText(/external providers are off/)).toBeInTheDocument();
  });
});
