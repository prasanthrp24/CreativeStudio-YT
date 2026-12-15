import { describe, expect, it } from "vitest";
import { formatAge, formatCount, formatDuration, formatPercent } from "./format";

describe("format", () => {
  it("formats numbers, durations, ages and percentages", () => {
    expect(formatCount(1_250_000)).toBe("1.3M");
    expect(formatCount(null)).toBe("–");
    expect(formatCount(971.5)).toBe("972");
    expect(formatDuration(425)).toBe("7:05");
    expect(formatDuration(3723)).toBe("1:02:03");
    const now = new Date("2026-12-15T00:00:00Z");
    expect(formatAge("2026-12-14T12:00:00Z", now)).toBe("today");
    expect(formatAge("2026-12-05T00:00:00Z", now)).toBe("10d ago");
    expect(formatAge("2024-12-01T00:00:00Z", now)).toBe("2y ago");
    expect(formatPercent(0.0612)).toBe("6.1%");
  });
});
