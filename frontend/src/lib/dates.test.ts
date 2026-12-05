import { describe, expect, it } from "vitest";
import { dateTimeLabel, dayLabel, monthLabel, monthRange } from "./dates";

describe("dates", () => {
  it("labels months and days in plain words", () => {
    expect(monthLabel("2026-03")).toBe("March 2026");
    expect(monthLabel("2026-03", true)).toBe("Mar 26");
    expect(dayLabel("2026-03-04")).toBe("4 Mar 2026");
    expect(dateTimeLabel("2026-03-04T09:05:00")).toBe("4 Mar 2026, 09:05");
  });

  it("lists months across a year end", () => {
    expect(monthRange("2025-11", "2026-02")).toEqual(["2025-11", "2025-12", "2026-01", "2026-02"]);
  });
});
