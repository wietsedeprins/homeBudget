"use client";

import { type FormEvent, useState } from "react";

import { DataNotice } from "@/components/DataNotice";
import { Empty, ErrorAlert } from "@/components/ui";
import {
  createMonthlyReport,
  fetchReport,
  fetchReports,
  type Report,
  reportMarkdownUrl,
  type ReportSummary,
} from "@/lib/api";
import { formatAmount, formatDate, formatDateTime, formatMonth, formatPercent } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

const BUDGET_LABELS = { ok: "Binnen budget", warning: "Bijna op", over: "Overschreden" } as const;

export type ReportsApi = {
  list: () => Promise<ReportSummary[]>;
  get: (id: number) => Promise<Report>;
  create: (month: string) => Promise<Report>;
  markdownUrl: (id: number) => string;
};

const DEFAULT_API: ReportsApi = {
  list: () => fetchReports(),
  get: (id) => fetchReport(id),
  create: createMonthlyReport,
  markdownUrl: reportMarkdownUrl,
};

function previousMonth(today = new Date()): string {
  const d = new Date(today.getFullYear(), today.getMonth() - 1, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

export function ReportsPage({
  api = DEFAULT_API,
  initialId,
}: {
  api?: ReportsApi;
  initialId?: number;
}) {
  const list = useLoad(api.list);
  const [selected, setSelected] = useState<number | null>(initialId ?? null);
  const [month, setMonth] = useState(previousMonth());
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const reports = list.data ?? [];
  const current = selected ?? reports[0]?.id ?? null;

  async function onCreate(event: FormEvent) {
    event.preventDefault();
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(month)) {
      setError("Kies een maand.");
      return;
    }
    setError(null);
    setBusy(true);
    try {
      const report = await api.create(month);
      setSelected(report.id);
      list.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rapport maken mislukt.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <form className="toolbar" onSubmit={onCreate} aria-label="Rapport maken">
        <label>
          Maand{" "}
          <input type="month" value={month} onChange={(e) => setMonth(e.target.value)} required />
        </label>
        <button type="submit" disabled={busy}>
          {busy ? "Bezig…" : "Rapport maken of vernieuwen"}
        </button>
        <span className="muted">
          FinanceOS maakt het rapport van de vorige maand automatisch zodra die volledig
          geïmporteerd is.
        </span>
      </form>
      <ErrorAlert message={list.error ?? error} />
      {list.data && reports.length === 0 ? (
        <section className="card">
          <Empty>Nog geen rapporten.</Empty>
        </section>
      ) : (
        <div className="report-layout">
          <section className="card">
            <h2>Rapporten</h2>
            <ul className="report-list">
              {reports.map((r) => (
                <li key={r.id}>
                  <button
                    type="button"
                    className="secondary small"
                    aria-current={r.id === current ? "true" : undefined}
                    onClick={() => setSelected(r.id)}
                  >
                    {formatMonth(r.period_start)}
                  </button>
                </li>
              ))}
            </ul>
          </section>
          {current !== null ? <ReportView api={api} id={current} /> : null}
        </div>
      )}
    </div>
  );
}

function ReportView({ api, id }: { api: ReportsApi; id: number }) {
  const report = useLoad(() => api.get(id), String(id));
  if (report.error) return <ErrorAlert message={report.error} />;
  if (!report.data) return <p role="status">Laden…</p>;
  const r = report.data;
  const c = r.content;
  const s = c.summary;
  const cur = s.currency;
  return (
    <article className="stack" aria-label={r.title}>
      <section className="card">
        <div className="card-header">
          <h2>{r.title}</h2>
          <a className="button secondary small" href={api.markdownUrl(r.id)} download>
            Download (Markdown)
          </a>
        </div>
        <p className="muted">
          Periode {formatDate(r.period_start)} – {formatDate(r.period_end)} · opgemaakt op{" "}
          {formatDateTime(r.created_at)}
          {s.partial_month ? " · de maand was toen nog niet volledig" : ""}
        </p>
        <DataNotice lastImport={c.meta.last_import_at ? formatDateTime(c.meta.last_import_at) : null} />
        <dl className="kv">
          <dt>Inkomsten</dt>
          <dd>{formatAmount(s.income, cur)}</dd>
          <dt>Uitgaven</dt>
          <dd>{formatAmount(s.expenses, cur)}</dd>
          <dt>Netto</dt>
          <dd>
            <strong>{formatAmount(s.net, cur)}</strong>{" "}
            <span className="muted">(vorige maand {formatAmount(s.previous_net, cur)})</span>
          </dd>
          <dt>Verrichtingen</dt>
          <dd>
            {s.transaction_count}
            {s.uncategorized_count > 0 ? `, waarvan ${s.uncategorized_count} zonder categorie` : ""}
          </dd>
        </dl>
      </section>

      {c.top_expense_categories.length > 0 ? (
        <section className="card">
          <h2>Grootste uitgaven</h2>
          <table className="table">
            <tbody>
              {c.top_expense_categories.map((t) => (
                <tr key={t.category}>
                  <td>{t.category}</td>
                  <td className="num">{formatAmount(t.total.replace(/^-/, ""), cur)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}

      {c.budgets.length > 0 ? (
        <section className="card">
          <h2>Budgetten</h2>
          <table className="table">
            <thead>
              <tr>
                <th>Categorie</th>
                <th className="num">Besteed</th>
                <th className="num">Budget</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {c.budgets.map((b) => (
                <tr key={b.category}>
                  <td>{b.category}</td>
                  <td className="num">{formatAmount(b.spent, b.currency)}</td>
                  <td className="num">{formatAmount(b.amount, b.currency)}</td>
                  <td>
                    <span className={`badge badge-${b.status}`}>{BUDGET_LABELS[b.status]}</span>{" "}
                    <small className="muted">{formatPercent(b.percent_used)}</small>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}

      <section className="card">
        <h2>Opvallend</h2>
        {c.insights.length === 0 ? (
          <Empty>Niets bijzonders deze maand.</Empty>
        ) : (
          <ul>
            {c.insights.map((i) => (
              <li key={`${i.kind}-${i.title}`}>
                <strong>{i.title}</strong> {i.detail}
              </li>
            ))}
          </ul>
        )}
        {c.recurring_changes.length > 0 ? (
          <>
            <h3>Prijswijzigingen</h3>
            <ul>
              {c.recurring_changes.map((rc) => (
                <li key={rc.name}>
                  {rc.name}:{" "}
                  {rc.previous_amount
                    ? `${formatAmount(rc.previous_amount.replace(/^-/, ""), rc.currency)} → `
                    : ""}
                  {formatAmount(rc.last_amount.replace(/^-/, ""), rc.currency)}
                </li>
              ))}
            </ul>
          </>
        ) : null}
        <p className="hint">
          Vraag Claude om toelichting: &quot;Leg het maandrapport van {formatMonth(r.period_start)} uit.&quot;
        </p>
      </section>
    </article>
  );
}
