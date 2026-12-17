import type { Category, CategoryTotal, MonthTotals } from "@/lib/api";
import { formatCents, formatMonthShort, toCents, toChartValue } from "@/lib/money";

export type MonthBar = {
  label: string;
  income: number;
  expenses: number;
  net: number;
  /** Originele decimale strings voor de tooltip. */
  raw: MonthTotals;
};

const isEmpty = (m: MonthTotals) => toCents(m.income) === 0n && toCents(m.expenses) === 0n;

/** Maanden voor de eerste maand met gegevens worden weggelaten (geen lege aanloop). */
export function seriesToBars(months: MonthTotals[]): MonthBar[] {
  const first = months.findIndex((m) => !isEmpty(m));
  return months.slice(first === -1 ? months.length : first).map((m) => ({
    label: formatMonthShort(m.month),
    income: toChartValue(m.income),
    expenses: toChartValue(m.expenses),
    net: toChartValue(m.net),
    raw: m,
  }));
}

export type BreakdownRow = {
  key: string;
  categoryId: number | null;
  name: string;
  color: string;
  /** Bedrag als positieve uitgave, geformatteerd. */
  amount: string;
  /** Breedte van de balk in procent t.o.v. de grootste post (0–100). */
  width: number;
  /** Verschil met vorige maand (positief = meer uitgegeven), geformatteerd of null. */
  change: string | null;
};

const FALLBACK_COLOR = "#9aa7b0";

/** Uitgaven per categorie, grootste eerst; alles na ``limit`` gaat in "Overige". */
export function expenseBreakdown(
  totals: CategoryTotal[],
  categories: Category[],
  currency = "EUR",
  limit = 7,
): BreakdownRow[] {
  const colors = new Map(categories.map((c) => [c.id, c.color ?? FALLBACK_COLOR]));
  const rows = totals
    .filter((t) => t.kind === "expense")
    .map((t) => ({
      total: t,
      spent: -toCents(t.total),
      previous: -toCents(t.previous_total),
    }))
    .filter((r) => r.spent > 0n)
    .sort((a, b) => (b.spent > a.spent ? 1 : b.spent < a.spent ? -1 : 0));

  const head = rows.slice(0, limit);
  const rest = rows.slice(limit);
  const items = head.map((r) => ({
    key: String(r.total.category_id ?? "none"),
    categoryId: r.total.category_id,
    name: r.total.name,
    color: r.total.category_id === null ? FALLBACK_COLOR : (colors.get(r.total.category_id) ?? FALLBACK_COLOR),
    spent: r.spent,
    diff: (r.spent - r.previous) as bigint | null,
  }));
  if (rest.length > 0) {
    items.push({
      key: "other",
      categoryId: null,
      name: `Overige (${rest.length})`,
      color: "#c5ced4",
      spent: rest.reduce((sum, r) => sum + r.spent, 0n),
      diff: null,
    });
  }
  const max = items.reduce((m, r) => (r.spent > m ? r.spent : m), 0n);
  return items.map((r) => ({
    key: r.key,
    categoryId: r.categoryId,
    name: r.name,
    color: r.color,
    amount: formatCents(r.spent, currency),
    width: max > 0n ? Number((r.spent * 1000n) / max) / 10 : 0,
    change:
      r.diff === null || r.diff === 0n
        ? null
        : `${r.diff > 0n ? "+" : "-"}${formatCents(r.diff > 0n ? r.diff : -r.diff, currency)}`,
  }));
}
