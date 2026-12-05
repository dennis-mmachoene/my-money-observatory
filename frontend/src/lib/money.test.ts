import { describe, expect, it } from "vitest";
import { compactRands, rands, signedPct, wholeRands } from "./money";

const nb = (s: string) => s.replace(/\u00a0/g, " ");

describe("money formatting", () => {
  it("formats cents as rands without floating point error", () => {
    expect(nb(rands(123456))).toBe("R1 234.56");
    expect(nb(rands(-123456))).toBe("-R1 234.56");
    expect(rands(5)).toBe("R0.05");
    expect(nb(rands(100000000001))).toBe("R1 000 000 000.01");
    expect(rands(0)).toBe("R0.00");
  });

  it("rounds to whole rands for headlines", () => {
    expect(nb(wholeRands(123450))).toBe("R1 235");
    expect(nb(wholeRands(123449))).toBe("R1 234");
    expect(nb(wholeRands(-99950))).toBe("-R1 000");
  });

  it("makes compact axis labels without rounding away the meaning", () => {
    expect(compactRands(1650000)).toBe("R16.5k");
    expect(compactRands(2200000)).toBe("R22k");
    expect(compactRands(55000)).toBe("R550");
    expect(compactRands(140000000)).toBe("R1.4m");
    expect(compactRands(-1650000)).toBe("-R16.5k");
  });

  it("signs percentages", () => {
    expect(signedPct(12.4)).toBe("+12%");
    expect(signedPct(-4.6)).toBe("-5%");
    expect(signedPct(0)).toBe("0%");
    expect(signedPct(null)).toBe("n/a");
  });
});
