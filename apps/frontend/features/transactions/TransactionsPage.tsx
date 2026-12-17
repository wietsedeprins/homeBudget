"use client";

import { useSearchParams } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Amount, CategoryOptions, Empty, ErrorAlert } from "@/components/ui";
import {
  type Account,
  type Category,
  fetchAccounts,
  fetchCategories,
  fetchTransactions,
  setTransactionCategory,
  type Transaction,
  type TransactionFilters,
  type TransactionPage,
} from "@/lib/api";
import { formatDate } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

const PAGE_SIZE = 50;

const SOURCE_LABELS: Record<NonNullable<Transaction["category_source"]>, string> = {
  rule: "regel",
  manual: "manueel",
  internal: "intern",
};

export type TransactionsApi = {
  transactions: (f: TransactionFilters) => Promise<TransactionPage>;
  categories: () => Promise<Category[]>;
  accounts: () => Promise<Account[]>;
  setCategory: (id: number, categoryId: number | null, createRule: boolean) => Promise<Transaction>;
};

const DEFAULT_API: TransactionsApi = {
  transactions: (f) => fetchTransactions(f),
  categories: () => fetchCategories(),
  accounts: () => fetchAccounts(),
  setCategory: setTransactionCategory,
};

type FormState = {
  q: string;
  account_id: string;
  category: string; // "" | "none" | id
  date_from: string;
  date_to: string;
  recurring: boolean;
};

function toFilters(form: FormState, offset: number): TransactionFilters {
  return {
    q: form.q.trim() || undefined,
    account_id: form.account_id ? Number.parseInt(form.account_id, 10) : null,
    category_id:
      form.category && form.category !== "none" ? Number.parseInt(form.category, 10) : null,
    uncategorized: form.category === "none",
    date_from: form.date_from || undefined,
    date_to: form.date_to || undefined,
    recurring: form.recurring || undefined,
    limit: PAGE_SIZE,
    offset,
  };
}

export function TransactionsPage({ api = DEFAULT_API }: { api?: TransactionsApi }) {
  const params = useSearchParams();
  const initial: FormState = {
    q: params.get("q") ?? "",
    account_id: params.get("account_id") ?? "",
    category: params.get("uncategorized") === "true" ? "none" : (params.get("category_id") ?? ""),
    date_from: params.get("date_from") ?? "",
    date_to: params.get("date_to") ?? "",
    recurring: params.get("recurring") === "true",
  };
  const [form, setForm] = useState<FormState>(initial);
  const [applied, setApplied] = useState<FormState>(initial);
  const [offset, setOffset] = useState(0);
  const [createRule, setCreateRule] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const meta = useLoad(() => Promise.all([api.categories(), api.accounts()]));
  const page = useLoad(
    () => api.transactions(toFilters(applied, offset)),
    JSON.stringify([applied, offset]),
  );
  const categories = meta.data?.[0] ?? [];
  const accounts = meta.data?.[1] ?? [];
  const byId = new Map(categories.map((c) => [c.id, c]));

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    setOffset(0);
    setApplied(form);
  }

  function reset() {
    const empty: FormState = {
      q: "",
      account_id: "",
      category: "",
      date_from: "",
      date_to: "",
      recurring: false,
    };
    setForm(empty);
    setApplied(empty);
    setOffset(0);
  }

  async function changeCategory(t: Transaction, value: string) {
    setSaveError(null);
    try {
      await api.setCategory(t.id, value === "" ? null : Number.parseInt(value, 10), createRule && value !== "");
      page.reload();
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : "Opslaan mislukt.");
    }
  }

  const data = page.data;
  const set = <K extends keyof FormState>(key: K, value: FormState[K]) =>
    setForm((f) => ({ ...f, [key]: value }));

  return (
    <div className="stack">
      <form className="card filters" onSubmit={onSubmit} aria-label="Filters">
        <label>
          Zoeken
          <input
            type="search"
            value={form.q}
            onChange={(e) => set("q", e.target.value)}
            placeholder="Omschrijving, tegenpartij, mededeling"
            maxLength={100}
          />
        </label>
        <label>
          Rekening
          <select value={form.account_id} onChange={(e) => set("account_id", e.target.value)}>
            <option value="">Alle rekeningen</option>
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name ?? "Rekening"} ({a.iban_masked})
              </option>
            ))}
          </select>
        </label>
        <label>
          Categorie
          <select value={form.category} onChange={(e) => set("category", e.target.value)}>
            <option value="">Alle categorieën</option>
            <option value="none">Zonder categorie</option>
            <CategoryOptions categories={categories} />
          </select>
        </label>
        <label>
          Van
          <input type="date" value={form.date_from} onChange={(e) => set("date_from", e.target.value)} />
        </label>
        <label>
          Tot en met
          <input type="date" value={form.date_to} onChange={(e) => set("date_to", e.target.value)} />
        </label>
        <label className="inline">
          <input
            type="checkbox"
            checked={form.recurring}
            onChange={(e) => set("recurring", e.target.checked)}
          />
          Enkel terugkerend
        </label>
        <button type="submit">Filteren</button>
        <button type="button" className="secondary" onClick={reset}>
          Wissen
        </button>
      </form>

      <section className="card">
        <div className="card-header">
          <h2>{data ? `${data.total} verrichting(en)` : "Verrichtingen"}</h2>
          <label className="inline">
            <input
              type="checkbox"
              checked={createRule}
              onChange={(e) => setCreateRule(e.target.checked)}
            />
            Bij een gewijzigde categorie ook een regel maken voor die tegenpartij
          </label>
        </div>
        <ErrorAlert message={page.error ?? saveError} />
        {data && data.items.length === 0 ? <Empty>Geen verrichtingen voor deze filters.</Empty> : null}
        {data && data.items.length > 0 ? (
          <table className="table">
            <thead>
              <tr>
                <th>Datum</th>
                <th>Omschrijving</th>
                <th>Categorie</th>
                <th className="num">Bedrag</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((t) => (
                <tr key={t.id}>
                  <td>{formatDate(t.booking_date)}</td>
                  <td className="wrap">
                    {t.counterparty ?? t.description}
                    <span className="sub">
                      {t.counterparty ? t.description : null}
                      {t.free_message ? ` · ${t.free_message}` : null}
                      {t.is_recurring ? " · terugkerend" : null}
                    </span>
                  </td>
                  <td>
                    <select
                      aria-label={`Categorie voor verrichting van ${formatDate(t.booking_date)}`}
                      value={t.category_id ?? ""}
                      onChange={(e) => changeCategory(t, e.target.value)}
                    >
                      <option value="">
                        {t.category_id === null ? "Zonder categorie" : "Automatisch (regels)"}
                      </option>
                      <CategoryOptions categories={categories} />
                    </select>
                    {t.category_source ? (
                      <span className="sub" title="Hoe deze categorie bepaald werd">
                        {SOURCE_LABELS[t.category_source]}
                        {t.category_id && !byId.has(t.category_id) ? " · onbekend" : null}
                      </span>
                    ) : null}
                  </td>
                  <td className="num">
                    <Amount value={t.amount} currency={t.currency} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
        {data && data.total > PAGE_SIZE ? (
          <div className="toolbar">
            <button
              type="button"
              className="secondary"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
            >
              Vorige
            </button>
            <span className="muted">
              {offset + 1}–{Math.min(offset + PAGE_SIZE, data.total)} van {data.total}
            </span>
            <button
              type="button"
              className="secondary"
              disabled={offset + PAGE_SIZE >= data.total}
              onClick={() => setOffset(offset + PAGE_SIZE)}
            >
              Volgende
            </button>
          </div>
        ) : null}
      </section>
    </div>
  );
}
