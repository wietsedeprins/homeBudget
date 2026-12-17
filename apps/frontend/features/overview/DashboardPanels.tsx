"use client";

import Link from "next/link";

import { Amount, CategoryLabel, Empty, ErrorAlert, ProgressBar } from "@/components/ui";
import {
  type AccountScope,
  type BudgetStatus,
  type Category,
  fetchBudgetStatus,
  fetchCategories,
  fetchMonthlySummary,
  fetchRecurring,
  fetchSavingsGoals,
  fetchSeries,
  fetchTransactions,
  type MonthlySummary,
  type Recurring,
  type SavingsGoal,
  type Series,
  scopeParams,
  type Transaction,
} from "@/lib/api";
import { formatAmount, formatDate, formatMonth, formatPercent, monthKey } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

import { expenseBreakdown, seriesToBars } from "./chartData";
import { IncomeExpenseChart } from "./IncomeExpenseChart";

export type DashboardData = {
  series: Series;
  summary: MonthlySummary;
  categories: Category[];
  budgets: BudgetStatus[];
  recurring: Recurring[];
  goals: SavingsGoal[];
  recent: Transaction[];
};

export async function loadDashboard(scope: AccountScope = ""): Promise<DashboardData> {
  const { account_id, account_kind } = scopeParams(scope);
  const [series, summary, categories, recurring, goals, recent] = await Promise.all([
    fetchSeries(12, scope),
    fetchMonthlySummary(scope),
    fetchCategories(),
    fetchRecurring(undefined, fetch, scope),
    fetchSavingsGoals(),
    fetchTransactions({ limit: 8, account_id, account_kind }),
  ]);
  const budgets = await fetchBudgetStatus(monthKey(summary.month), scope);
  return { series, summary, categories, budgets, recurring, goals, recent: recent.items };
}

export function DashboardPanels({
  load = loadDashboard,
  scope = "",
}: {
  load?: (scope: AccountScope) => Promise<DashboardData>;
  scope?: AccountScope;
}) {
  const { data, error } = useLoad(() => load(scope), scope);
  if (error) return <ErrorAlert message={`Dashboard kon niet geladen worden: ${error}`} />;
  if (!data) return null;
  if (data.summary.data.last_transaction_date === null) return null; // nog geen import

  const byId = new Map(data.categories.map((c) => [c.id, c]));
  const breakdown = expenseBreakdown(data.summary.categories, data.categories, data.summary.currency);
  const month = formatMonth(data.summary.month);
  const upcoming = data.recurring.filter((r) => r.status !== "ignored").slice(0, 6);

  return (
    <>
      <div className="two-col">
        <section className="card">
          <div className="card-header">
            <h2>Inkomsten en uitgaven per maand</h2>
          </div>
          <IncomeExpenseChart data={seriesToBars(data.series.months)} />
        </section>

        <section className="card">
          <div className="card-header">
            <h2>Uitgaven per categorie – {month}</h2>
            <Link href="/transacties">Alle verrichtingen</Link>
          </div>
          {breakdown.length === 0 ? (
            <Empty>Geen uitgaven in deze maand.</Empty>
          ) : (
            <ul className="bar-list" aria-label="Uitgaven per categorie">
              {breakdown.map((row) => (
                <li key={row.key}>
                  <div className="bar-row">
                    <span className="category-label">
                      <span className="swatch" style={{ background: row.color }} aria-hidden />
                      {row.categoryId !== null ? (
                        <Link href={`/transacties?category_id=${row.categoryId}`}>{row.name}</Link>
                      ) : (
                        row.name
                      )}
                    </span>
                    <span className="num">
                      {row.amount}
                      {row.change ? <small className="muted"> ({row.change})</small> : null}
                    </span>
                  </div>
                  <div className="bar-track">
                    <span style={{ width: `${row.width}%`, background: row.color }} />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <div className="two-col">
        <section className="card">
          <div className="card-header">
            <h2>Budgetten – {month}</h2>
            <Link href="/budgetten">Beheren</Link>
          </div>
          {data.budgets.length === 0 ? (
            <Empty>
              Nog geen budgetten. <Link href="/budgetten">Stel er een in</Link>.
            </Empty>
          ) : (
            <ul className="bar-list">
              {data.budgets.map((b) => (
                <li key={b.budget_id}>
                  <div className="bar-row">
                    <span>{b.category_name}</span>
                    <span className="num">
                      {formatAmount(b.spent, b.currency)} / {formatAmount(b.amount, b.currency)}
                    </span>
                  </div>
                  <ProgressBar
                    percent={b.percent_used}
                    tone={b.status}
                    label={`${b.category_name}: ${formatPercent(b.percent_used)} gebruikt`}
                  />
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <h2>Terugkerende betalingen</h2>
            <Link href="/abonnementen">Alle</Link>
          </div>
          {upcoming.length === 0 ? (
            <Empty>Nog geen terugkerende betalingen herkend.</Empty>
          ) : (
            <table className="table">
              <tbody>
                {upcoming.map((r) => (
                  <tr key={r.id}>
                    <td>
                      {r.name}
                      {r.price_changed ? <span className="badge badge-warning"> prijs gewijzigd</span> : null}
                    </td>
                    <td className="muted">verwacht {formatDate(r.next_expected_date)}</td>
                    <td className="num">
                      <Amount value={r.last_amount} currency={r.currency} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>

      <div className="two-col">
        <section className="card">
          <div className="card-header">
            <h2>Recente verrichtingen</h2>
            <Link href="/transacties">Alle</Link>
          </div>
          <table className="table">
            <tbody>
              {data.recent.map((t) => (
                <tr key={t.id}>
                  <td>{formatDate(t.booking_date)}</td>
                  <td className="wrap">
                    {t.counterparty ?? t.description}
                    <span className="sub">
                      <CategoryLabel category={t.category_id ? byId.get(t.category_id) : null} />
                    </span>
                  </td>
                  <td className="num">
                    <Amount value={t.amount} currency={t.currency} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <section className="card">
          <div className="card-header">
            <h2>Spaardoelen</h2>
            <Link href="/spaardoelen">Beheren</Link>
          </div>
          {data.goals.length === 0 ? (
            <Empty>
              Nog geen spaardoelen. <Link href="/spaardoelen">Voeg er een toe</Link>.
            </Empty>
          ) : (
            <ul className="bar-list">
              {data.goals.map((g) => (
                <li key={g.id}>
                  <div className="bar-row">
                    <span>{g.name}</span>
                    <span className="num">
                      {formatAmount(g.current_amount, g.currency)} /{" "}
                      {formatAmount(g.target_amount, g.currency)}
                    </span>
                  </div>
                  <ProgressBar percent={g.percent} label={`${g.name}: ${formatPercent(g.percent)}`} />
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </>
  );
}
