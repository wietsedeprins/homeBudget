import { describe, expect, it } from "vitest";

import type { Category, CategoryTotal } from "@/lib/api";

import { expenseBreakdown, seriesToBars } from "./chartData";

const cat = (id: number, name: string, color = "#111111"): Category => ({
  id,
  name,
  kind: "expense",
  color,
  is_system: true,
});

const total = (
  category_id: number | null,
  name: string,
  value: string,
  previous = "0.00",
  kind: CategoryTotal["kind"] = "expense",
): CategoryTotal => ({
  category_id,
  name,
  kind,
  total: value,
  count: 1,
  previous_total: previous,
  change: "0.00",
});

describe("expenseBreakdown", () => {
  it("sorteert uitgaven, negeert inkomsten en terugbetalingen en vergelijkt met vorige maand", () => {
    const rows = expenseBreakdown(
      [
        total(1, "Boodschappen", "-250.40", "-200.40"),
        total(2, "Wonen", "-950.00", "-950.00"),
        total(3, "Loon", "2650.00", "0.00", "income"),
        total(4, "Terugbetaling", "15.00"),
        total(null, "Zonder categorie", "-12.10"),
      ],
      [cat(1, "Boodschappen", "#237a7a"), cat(2, "Wonen", "#8e5b3d")],
    );
    expect(rows.map((r) => r.name)).toEqual(["Wonen", "Boodschappen", "Zonder categorie"]);
    expect(rows[0]).toMatchObject({ amount: "€ 950,00", width: 100, change: null, color: "#8e5b3d" });
    expect(rows[1]).toMatchObject({ amount: "€ 250,40", change: "+€ 50,00" });
    expect(rows[1].width).toBeCloseTo(26.3, 1);
    expect(rows[2].color).toBe("#9aa7b0");
  });

  it("groepeert kleine posten onder Overige", () => {
    const totals = Array.from({ length: 9 }, (_, i) => total(i + 1, `C${i + 1}`, `-${10 - i}.00`));
    const rows = expenseBreakdown(totals, [], "EUR", 7);
    expect(rows).toHaveLength(8);
    expect(rows[7]).toMatchObject({ name: "Overige (2)", amount: "€ 5,00", categoryId: null });
  });
});

describe("seriesToBars", () => {
  it("zet decimale strings om naar grafiekwaarden en behoudt het origineel", () => {
    const [bar] = seriesToBars([
      { month: "2026-11-01", income: "2650.00", expenses: "1187.84", net: "1462.16" },
    ]);
    expect(bar).toMatchObject({ label: "nov '26", income: 2650, expenses: 1187.84 });
    expect(bar.raw.expenses).toBe("1187.84");
  });

  it("laat lege maanden voor de eerste gegevens weg, maar niet daarna", () => {
    const empty = (month: string) => ({ month, income: "0.00", expenses: "0.00", net: "0.00" });
    const bars = seriesToBars([
      empty("2026-08-01"),
      { month: "2026-09-01", income: "10.00", expenses: "0.00", net: "10.00" },
      empty("2026-10-01"),
    ]);
    expect(bars.map((b) => b.label)).toEqual(["sep '26", "okt '26"]);
    expect(seriesToBars([empty("2026-08-01")])).toEqual([]);
  });
});
