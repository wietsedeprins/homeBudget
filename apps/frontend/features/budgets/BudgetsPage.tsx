"use client";

import { type FormEvent, useState } from "react";

import { AccountScopeSelect } from "@/components/AccountScopeSelect";
import { CategoryOptions, Empty, ErrorAlert, MonthPicker, ProgressBar } from "@/components/ui";
import {
  type Account,
  type AccountScope,
  type Budget,
  type BudgetStatus,
  type Category,
  createBudget,
  deleteBudget,
  fetchAccounts,
  fetchBudgets,
  fetchBudgetStatus,
  fetchCategories,
  fetchMonthlySummary,
  updateBudget,
} from "@/lib/api";
import { formatAmount, formatMonth, formatPercent, monthKey, parseAmountInput } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

const STATUS_LABELS: Record<BudgetStatus["status"], string> = {
  ok: "Binnen budget",
  warning: "Bijna op",
  over: "Overschreden",
};

export type BudgetsApi = {
  latestMonth: () => Promise<string>;
  status: (month: string, scope: AccountScope) => Promise<BudgetStatus[]>;
  /** Rekeningen voor de rekeningkeuze; zonder keuze tellen alle zichtbare rekeningen. */
  accounts?: () => Promise<Account[]>;
  budgets: () => Promise<Budget[]>;
  categories: () => Promise<Category[]>;
  create: typeof createBudget;
  update: typeof updateBudget;
  remove: typeof deleteBudget;
};

const DEFAULT_API: BudgetsApi = {
  latestMonth: async () => monthKey((await fetchMonthlySummary()).month),
  status: (m, scope) => fetchBudgetStatus(m, scope),
  accounts: () => fetchAccounts(),
  budgets: () => fetchBudgets(),
  categories: () => fetchCategories(),
  create: createBudget,
  update: updateBudget,
  remove: deleteBudget,
};

export function BudgetsPage({ api = DEFAULT_API }: { api?: BudgetsApi }) {
  const initial = useLoad(api.latestMonth);
  const [picked, setPicked] = useState<string | null>(null);
  const month = picked ?? initial.data;
  if (initial.error) return <ErrorAlert message={initial.error} />;
  if (!month) return null;
  return <BudgetsForMonth api={api} month={month} onMonth={setPicked} />;
}

function BudgetsForMonth({
  api,
  month,
  onMonth,
}: {
  api: BudgetsApi;
  month: string;
  onMonth: (m: string) => void;
}) {
  const [scope, setScope] = useState<AccountScope>("");
  const accountList = useLoad(() => (api.accounts ? api.accounts() : Promise.resolve([])));
  const status = useLoad(() => api.status(month, scope), `${month}|${scope}`);
  const lists = useLoad(() => Promise.all([api.budgets(), api.categories()]));
  const [error, setError] = useState<string | null>(null);
  const [categoryId, setCategoryId] = useState("");
  const [amount, setAmount] = useState("");
  const [editing, setEditing] = useState<{ id: number; amount: string } | null>(null);

  const budgets = lists.data?.[0] ?? [];
  const categories = (lists.data?.[1] ?? []).filter((c) => c.kind === "expense");
  const byBudget = new Map(budgets.map((b) => [b.id, b]));

  function refresh() {
    status.reload();
    lists.reload();
  }

  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      refresh();
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Opslaan mislukt.");
      return false;
    }
  }

  async function onCreate(event: FormEvent) {
    event.preventDefault();
    const value = parseAmountInput(amount);
    if (!categoryId || !value || value === "0.00") {
      setError("Kies een categorie en een bedrag groter dan nul (bv. 350 of 350,00).");
      return;
    }
    const ok = await run(() =>
      api.create({ category_id: Number.parseInt(categoryId, 10), amount: value, start_month: month }),
    );
    if (ok) {
      setCategoryId("");
      setAmount("");
    }
  }

  async function onSaveEdit(event: FormEvent) {
    event.preventDefault();
    if (!editing) return;
    const value = parseAmountInput(editing.amount);
    if (!value || value === "0.00") {
      setError("Ongeldig bedrag.");
      return;
    }
    if (await run(() => api.update(editing.id, { amount: value }))) setEditing(null);
  }

  const rows = status.data ?? [];
  return (
    <div className="stack">
      <div className="toolbar">
        <MonthPicker month={month} onChange={onMonth} />
        <AccountScopeSelect accounts={accountList.data ?? []} value={scope} onChange={setScope} />
        <span className="muted">
          Besteed = uitgaven min terugbetalingen in die categorie, op basis van geïmporteerde gegevens.
        </span>
      </div>
      <ErrorAlert message={status.error ?? lists.error ?? error} />

      <section className="card">
        <h2>Budgetten voor {formatMonth(`${month}-01`)}</h2>
        {rows.length === 0 ? (
          <Empty>Geen budgetten voor deze maand.</Empty>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Categorie</th>
                <th className="num">Besteed</th>
                <th className="num">Budget</th>
                <th className="num">Resterend</th>
                <th style={{ width: "22%" }}>Gebruik</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {rows.map((b) => (
                <tr key={b.budget_id}>
                  <td>
                    {b.category_name}
                    <span className={`badge badge-${b.status}`}> {STATUS_LABELS[b.status]}</span>
                  </td>
                  <td className="num">{formatAmount(b.spent, b.currency)}</td>
                  <td className="num">
                    {editing?.id === b.budget_id ? (
                      <form onSubmit={onSaveEdit} className="form-row" style={{ justifyContent: "flex-end" }}>
                        <input
                          aria-label="Nieuw budgetbedrag"
                          value={editing.amount}
                          onChange={(e) => setEditing({ id: b.budget_id, amount: e.target.value })}
                          inputMode="decimal"
                          size={8}
                        />
                        <button type="submit" className="small">
                          Bewaar
                        </button>
                      </form>
                    ) : (
                      formatAmount(b.amount, b.currency)
                    )}
                  </td>
                  <td className="num">{formatAmount(b.remaining, b.currency)}</td>
                  <td>
                    <ProgressBar
                      percent={b.percent_used}
                      tone={b.status}
                      label={`${b.category_name}: ${formatPercent(b.percent_used)} gebruikt`}
                    />
                    <small className="muted">{formatPercent(b.percent_used)}</small>
                  </td>
                  <td>
                    <div className="actions">
                      <button
                        type="button"
                        className="secondary small"
                        onClick={() =>
                          setEditing({ id: b.budget_id, amount: b.amount.replace(".", ",") })
                        }
                      >
                        Wijzig
                      </button>
                      <button
                        type="button"
                        className="danger small"
                        onClick={() => {
                          const startsHere = byBudget.get(b.budget_id)?.start_month.slice(0, 7) === month;
                          const question = startsHere
                            ? `Budget voor ${b.category_name} verwijderen?`
                            : `Budget voor ${b.category_name} verwijderen? Het geldt sinds ${formatMonth(byBudget.get(b.budget_id)?.start_month ?? `${month}-01`)} en verdwijnt dan ook voor die maanden.`;
                          if (window.confirm(question)) void run(() => api.remove(b.budget_id));
                        }}
                      >
                        Verwijder
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <form className="card" onSubmit={onCreate} aria-label="Nieuw budget">
        <h2>Nieuw maandbudget vanaf {formatMonth(`${month}-01`)}</h2>
        <div className="form-row">
          <label>
            Categorie
            <select value={categoryId} onChange={(e) => setCategoryId(e.target.value)} required>
              <option value="">Kies…</option>
              <CategoryOptions categories={categories} />
            </select>
          </label>
          <label>
            Bedrag per maand (€)
            <input
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              inputMode="decimal"
              placeholder="350,00"
              required
            />
          </label>
          <button type="submit">Toevoegen</button>
        </div>
        <p className="hint">
          Een budget geldt vanaf de gekozen maand tot een nieuw budget voor dezelfde categorie start.
        </p>
      </form>
    </div>
  );
}
