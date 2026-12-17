"use client";

import Link from "next/link";
import { useState } from "react";

import { AccountScopeSelect } from "@/components/AccountScopeSelect";
import { DataNotice } from "@/components/DataNotice";
import { Empty, ErrorAlert } from "@/components/ui";
import {
  type Account,
  type AccountScope,
  type Confidence,
  dismissOpportunity,
  fetchAccounts,
  fetchOpportunities,
  type Opportunity,
  type OpportunityReport,
  restoreOpportunity,
} from "@/lib/api";
import { formatAmount, formatDate } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

const CONFIDENCE: Record<Confidence, { label: string; badge: string }> = {
  high: { label: "Hoge zekerheid", badge: "badge-ok" },
  medium: { label: "Waarschijnlijk", badge: "badge-info" },
  low: { label: "Na te gaan", badge: "badge-muted" },
};

export type OpportunitiesApi = {
  accounts: () => Promise<Account[]>;
  load: (scope: AccountScope) => Promise<OpportunityReport>;
  dismiss: (key: string) => Promise<unknown>;
  restore: (key: string) => Promise<unknown>;
};

const DEFAULT_API: OpportunitiesApi = {
  accounts: () => fetchAccounts(),
  load: (scope) => fetchOpportunities(scope),
  dismiss: dismissOpportunity,
  restore: restoreOpportunity,
};

export function OpportunitiesPage({ api = DEFAULT_API }: { api?: OpportunitiesApi }) {
  const accounts = useLoad(api.accounts);
  const [scope, setScope] = useState<AccountScope>("");
  const report = useLoad(() => api.load(scope), scope);
  const [showHidden, setShowHidden] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function act(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      report.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Opslaan mislukt.");
    }
  }

  const data = report.data;
  const active = data?.opportunities.filter((o) => !o.dismissed) ?? [];
  const dismissed = data?.opportunities.filter((o) => o.dismissed) ?? [];

  return (
    <div className="stack">
      <DataNotice
        lastImport={
          data?.last_transaction_date ? `gegevens t.e.m. ${formatDate(data.last_transaction_date)}` : null
        }
      />
      <div className="toolbar">
        <AccountScopeSelect accounts={accounts.data ?? []} value={scope} onChange={setScope} />
      </div>
      <ErrorAlert message={report.error ?? accounts.error ?? error} />

      {data ? (
        <section className="card savings-total">
          <h2>Mogelijke besparing per jaar</h2>
          <p className="big-number">{formatAmount(data.total_yearly, data.currency)}</p>
          <p className="muted">
            {data.scope_label}
            {data.period_start && data.period_end
              ? `, berekend op ${formatDate(data.period_start)} – ${formatDate(data.period_end)}.`
              : "."}{" "}
            Indicatief: de bedragen komen uit je geïmporteerde verrichtingen, niet uit een advies.
          </p>
        </section>
      ) : null}

      {data && active.length === 0 ? (
        <Empty>
          {data.period_start
            ? "Geen besparingskansen gevonden in deze periode."
            : "Nog geen gegevens: importeer eerst een KBC CSV-bestand."}
        </Empty>
      ) : null}

      <ul className="opportunity-list" aria-label="Besparingskansen">
        {active.map((o) => (
          <OpportunityCard key={o.key} item={o} onAction={() => act(() => api.dismiss(o.key))} />
        ))}
      </ul>

      {dismissed.length > 0 ? (
        <section className="card">
          <label className="inline-check">
            <input type="checkbox" checked={showHidden} onChange={(e) => setShowHidden(e.target.checked)} />
            Verborgen kansen tonen ({dismissed.length})
          </label>
          {showHidden ? (
            <ul className="opportunity-list" aria-label="Verborgen kansen">
              {dismissed.map((o) => (
                <OpportunityCard key={o.key} item={o} onAction={() => act(() => api.restore(o.key))} />
              ))}
            </ul>
          ) : null}
        </section>
      ) : null}

      {data ? (
        <details className="card">
          <summary>Hoe wordt dit berekend?</summary>
          <ul>
            {data.method.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  );
}

function OpportunityCard({ item, onAction }: { item: Opportunity; onAction: () => void }) {
  const conf = CONFIDENCE[item.confidence];
  return (
    <li className="card opportunity">
      <div className="opportunity-head">
        <div>
          <h3>{item.title}</h3>
          <span className={`badge ${conf.badge}`}>{conf.label}</span>
        </div>
        <div className="opportunity-amount">
          {item.yearly_saving ? (
            <>
              <strong>{formatAmount(item.yearly_saving, item.currency)} per jaar</strong>
              {item.monthly_saving ? (
                <small className="muted">{formatAmount(item.monthly_saving, item.currency)} per maand</small>
              ) : null}
            </>
          ) : (
            <small className="muted">Bedrag hangt af van je keuze</small>
          )}
        </div>
      </div>
      <p>{item.explanation}</p>
      {item.evidence.length > 0 ? (
        <details>
          <summary>Onderbouwing</summary>
          <table className="table">
            <tbody>
              {item.evidence.map((e) => (
                <tr key={e.label}>
                  <td>{e.label}</td>
                  <td className="num">
                    {e.amount ? formatAmount(e.amount, item.currency) : null}
                    {e.amount && e.text ? " " : null}
                    {e.text}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      ) : null}
      <div className="actions">
        <Link href={item.link}>Bekijken</Link>
        <button type="button" className="secondary" onClick={onAction}>
          {item.dismissed ? "Terugzetten" : "Verbergen"}
        </button>
      </div>
    </li>
  );
}
