"use client";

import { useState } from "react";

import { Amount, CategoryLabel, Empty, ErrorAlert } from "@/components/ui";
import {
  type Category,
  fetchCategories,
  fetchRecurring,
  type Frequency,
  type Recurring,
  type RecurringStatus,
  updateRecurring,
} from "@/lib/api";
import { formatAmount, formatDate } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

export const FREQUENCY_LABELS: Record<Frequency, string> = {
  weekly: "Wekelijks",
  monthly: "Maandelijks",
  quarterly: "Per kwartaal",
  yearly: "Jaarlijks",
};

const STATUS_LABELS: Record<RecurringStatus, string> = {
  detected: "Herkend",
  confirmed: "Bevestigd",
  ignored: "Genegeerd",
};

type View = "active" | "ignored";

export type RecurringApi = {
  list: (status?: RecurringStatus) => Promise<Recurring[]>;
  categories: () => Promise<Category[]>;
  update: (id: number, status: RecurringStatus) => Promise<Recurring>;
};

const DEFAULT_API: RecurringApi = {
  list: (s) => fetchRecurring(s),
  categories: () => fetchCategories(),
  update: updateRecurring,
};

export function RecurringPage({ api = DEFAULT_API }: { api?: RecurringApi }) {
  const [view, setView] = useState<View>("active");
  const items = useLoad(() => api.list(view === "ignored" ? "ignored" : undefined), view);
  const categories = useLoad(api.categories);
  const [error, setError] = useState<string | null>(null);
  const byId = new Map((categories.data ?? []).map((c) => [c.id, c]));

  async function setStatus(r: Recurring, status: RecurringStatus) {
    setError(null);
    try {
      await api.update(r.id, status);
      items.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Opslaan mislukt.");
    }
  }

  const rows = items.data ?? [];
  const outgoing = rows.filter((r) => r.last_amount.startsWith("-"));
  const incoming = rows.filter((r) => !r.last_amount.startsWith("-"));

  function table(list: Recurring[], title: string) {
    return (
      <section className="card">
        <h2>
          {title} ({list.length})
        </h2>
        {list.length === 0 ? (
          <Empty>Geen.</Empty>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Naam</th>
                <th>Frequentie</th>
                <th>Categorie</th>
                <th className="num">Laatste bedrag</th>
                <th>Laatst / verwacht</th>
                <th>Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {list.map((r) => (
                <tr key={r.id}>
                  <td className="wrap">
                    {r.name}
                    <span className="sub">{r.occurrences} keer sinds {formatDate(r.first_date)}</span>
                  </td>
                  <td>{FREQUENCY_LABELS[r.frequency]}</td>
                  <td>
                    <CategoryLabel category={r.category_id ? byId.get(r.category_id) : null} />
                  </td>
                  <td className="num">
                    <Amount value={r.last_amount} currency={r.currency} />
                    {r.price_changed && r.previous_amount ? (
                      <span className="sub">
                        <span className="badge badge-warning">
                          was {formatAmount(r.previous_amount, r.currency)}
                        </span>
                      </span>
                    ) : null}
                  </td>
                  <td>
                    {formatDate(r.last_date)}
                    <span className="sub">verwacht {formatDate(r.next_expected_date)}</span>
                  </td>
                  <td>
                    <span className={`badge ${r.status === "confirmed" ? "badge-ok" : "badge-muted"}`}>
                      {STATUS_LABELS[r.status]}
                    </span>
                  </td>
                  <td>
                    <div className="actions">
                      {r.status !== "confirmed" ? (
                        <button type="button" className="secondary small" onClick={() => setStatus(r, "confirmed")}>
                          Bevestig
                        </button>
                      ) : null}
                      {r.status !== "ignored" ? (
                        <button type="button" className="secondary small" onClick={() => setStatus(r, "ignored")}>
                          Negeer
                        </button>
                      ) : (
                        <button type="button" className="secondary small" onClick={() => setStatus(r, "detected")}>
                          Herstel
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    );
  }

  return (
    <div className="stack">
      <div className="toolbar">
        <div className="form-row" role="group" aria-label="Weergave">
          <button
            type="button"
            className={view === "active" ? undefined : "secondary"}
            aria-pressed={view === "active"}
            onClick={() => setView("active")}
          >
            Actief
          </button>
          <button
            type="button"
            className={view === "ignored" ? undefined : "secondary"}
            aria-pressed={view === "ignored"}
            onClick={() => setView("ignored")}
          >
            Genegeerd
          </button>
        </div>
        <span className="muted">
          Automatisch herkend uit geïmporteerde verrichtingen; bevestig of negeer een reeks.
        </span>
      </div>
      <ErrorAlert message={items.error ?? error} />
      {items.data ? (
        view === "ignored" ? (
          table(rows, "Genegeerde reeksen")
        ) : (
          <>
            {table(outgoing, "Abonnementen en vaste uitgaven")}
            {table(incoming, "Terugkerende inkomsten")}
          </>
        )
      ) : null}
    </div>
  );
}
