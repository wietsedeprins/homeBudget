import { describe, expect, it } from "vitest";

import { formatAmount, formatCents, formatDate, formatMonth, sumAmounts, toCents } from "./money";

describe("money", () => {
  it("rekent exact in centen", () => {
    expect(toCents("-123.45")).toBe(-12345n);
    expect(toCents("2500")).toBe(250000n);
    expect(toCents("0.1")).toBe(10n);
    // 0.1 + 0.2 is in floating-point 0.30000000000000004
    expect(sumAmounts(["0.10", "0.20"])).toBe(30n);
  });

  it("weigert ongeldige bedragen", () => {
    expect(() => toCents("1,23")).toThrow();
    expect(() => toCents("1.234")).toThrow();
    expect(() => toCents("abc")).toThrow();
  });

  it("formatteert in nl-BE-notatie", () => {
    expect(formatAmount("2519.55")).toBe("€ 2.519,55");
    expect(formatAmount("-1234567.8")).toBe("-€ 1.234.567,80");
    expect(formatAmount("0.05", "USD")).toBe("$ 0,05");
    expect(formatCents(0n, "CHF")).toBe("CHF 0,00");
  });

  it("formatteert datums zonder tijdzone-verschuiving", () => {
    expect(formatDate("2026-12-02")).toBe("02/12/2026");
    expect(formatDate("2026-12-17T23:30:00+00:00")).toBe("17/12/2026");
  });

  it("formatteert maanden in het Nederlands", () => {
    expect(formatMonth("2026-12-01")).toBe("december 2026");
    expect(formatMonth("2027-03")).toBe("maart 2027");
  });
});
