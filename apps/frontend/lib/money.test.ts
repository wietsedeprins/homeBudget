import { describe, expect, it } from "vitest";

import {
  formatAmount,
  formatBytes,
  formatCents,
  formatDate,
  formatDateTime,
  formatMonth,
  sumAmounts,
  toCents,
} from "./money";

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

import {
  formatMonthShort,
  formatPercent,
  parseAmountInput,
  shiftMonth,
  toChartValue,
} from "./money";

describe("hulpfuncties Sprint 3", () => {
  it("parseAmountInput aanvaardt Belgische en punt-notatie", () => {
    expect(parseAmountInput("350")).toBe("350.00");
    expect(parseAmountInput("12,5")).toBe("12.50");
    expect(parseAmountInput("1.234,56")).toBe("1234.56");
    expect(parseAmountInput("€ 10.5")).toBe("10.50");
    expect(parseAmountInput("2.500")).toBe("2500.00");
    expect(parseAmountInput("1.250.000")).toBe("1250000.00");
    expect(parseAmountInput("1,234")).toBeNull();
    expect(parseAmountInput("-5")).toBeNull();
    expect(parseAmountInput("abc")).toBeNull();
  });

  it("maanden verschuiven over jaargrenzen", () => {
    expect(shiftMonth("2026-12", 1)).toBe("2027-01");
    expect(shiftMonth("2026-01", -1)).toBe("2025-12");
    expect(shiftMonth("2026-05", -17)).toBe("2024-12");
  });

  it("formatteert percentages, korte maanden en grafiekwaarden", () => {
    expect(formatPercent("80.5")).toBe("80,5 %");
    expect(formatPercent("100.0")).toBe("100 %");
    expect(formatMonthShort("2026-03-01")).toBe("mrt '26");
    expect(toChartValue("-1187.84")).toBe(-1187.84);
  });

  it("formatteert tijdstippen in Belgische tijd en bestandsgroottes", () => {
    expect(formatDateTime("2026-12-17T08:05:00Z")).toBe("17/12/2026 09:05");
    expect(formatDateTime("2026-07-01T22:30:00+00:00")).toBe("02/07/2026 00:30");
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(1536)).toBe("1,5 kB");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5,0 MB");
  });
});
