"use client";

import { useEffect, useState } from "react";

import { DataNotice } from "@/components/DataNotice";
import { StatCard } from "@/components/StatCard";
import {
  type Account,
  accountsInScope,
  type AccountScope,
  fetchAccounts,
  fetchImports,
  fetchMonthlySummary,
  type ImportRecord,
  type MonthlySummary,
} from "@/lib/api";
import { formatAmount, formatCents, formatDate, formatMonth, sumAmounts } from "@/lib/money";

const EMPTY = "—";
const NO_DATA = "Nog geen gegevens: importeer eerst een KBC CSV-bestand.";

export type OverviewSnapshot = {
  accounts: Account[];
  imports: ImportRecord[];
  summary: MonthlySummary | null;
};

async function loadSnapshot(scope: AccountScope = ""): Promise<OverviewSnapshot> {
  const [accounts, imports, summary] = await Promise.all([
    fetchAccounts(),
    fetchImports(),
    fetchMonthlySummary(scope),
  ]);
  return { accounts, imports, summary };
}

function monthHint(summary: MonthlySummary | null, previous: string | null): string {
  if (!summary || summary.transaction_count === 0) return NO_DATA;
  return previous ? `Vorige maand: ${previous}` : "";
}

export function totalBalance(accounts: Account[]): string | null {
  const withBalance = accounts.filter((a) => a.last_balance !== null);
  if (withBalance.length === 0) return null;
  const currencies = new Set(withBalance.map((a) => a.currency));
  if (currencies.size !== 1) return null; // geen optelling over munteenheden heen
  const [currency] = currencies;
  return formatCents(sumAmounts(withBalance.map((a) => a.last_balance as string)), currency);
}

export function OverviewData({
  load = loadSnapshot,
  scope = "",
}: {
  load?: (scope: AccountScope) => Promise<OverviewSnapshot>;
  scope?: AccountScope;
}) {
  const [data, setData] = useState<OverviewSnapshot | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    load(scope)
      .then((d) => {
        if (!active) return;
        setData(d);
        setFailed(false);
      })
      .catch(() => active && setFailed(true));
    return () => {
      active = false;
    };
  }, [load, scope]);

  const lastImport = data?.imports.find((i) => i.status === "completed") ?? null;
  const shown = data ? accountsInScope(data.accounts, scope) : [];
  const balance = data ? totalBalance(shown) : null;
  const withoutBalance = shown.filter((a) => a.last_balance === null).length;
  // Meest recente verrichting over alle rekeningen; anders de periode van de laatste import.
  const dataUntil = data?.summary?.data.last_transaction_date ?? lastImport?.period_end ?? null;
  const balanceHint =
    withoutBalance > 0
      ? `Som van de laatst bekende saldi; ${withoutBalance} rekening(en) zonder saldo-informatie niet meegeteld.`
      : "Som van de laatst bekende saldi, geen live KBC-saldo.";
  const summary = data?.summary && data.summary.transaction_count > 0 ? data.summary : null;
  const lastDate = summary?.data.last_transaction_date ?? null;
  // Een maand waarin de laatste gegevens vallen is (meestal) onvolledig: toon tot wanneer.
  const partial =
    summary && lastDate && lastDate.slice(0, 7) === summary.month.slice(0, 7)
      ? ` (t.e.m. ${formatDate(lastDate).slice(0, 5)})`
      : "";
  const monthLabel = summary ? `${formatMonth(summary.month)}${partial}` : "deze maand";
  const cur = summary?.currency ?? "EUR";

  return (
    <>
      <DataNotice
        lastImport={
          lastImport
            ? `${formatDate(lastImport.created_at)}` +
              (dataUntil ? `, gegevens t.e.m. ${formatDate(dataUntil)}` : "")
            : null
        }
      />
      {failed ? (
        <p className="alert alert-error" role="alert">
          Gegevens konden niet geladen worden. Draait de backend?
        </p>
      ) : null}

      <div className="grid">
        <StatCard
          label="Saldo (laatst geïmporteerd)"
          value={balance ?? EMPTY}
          hint={balance ? balanceHint : NO_DATA}
        />
        <StatCard
          label={`Inkomsten ${monthLabel}`}
          value={summary ? formatAmount(summary.income, cur) : EMPTY}
          hint={monthHint(summary, summary && formatAmount(summary.previous_income, cur))}
        />
        <StatCard
          label={`Uitgaven ${monthLabel}`}
          value={summary ? formatAmount(summary.expenses, cur) : EMPTY}
          hint={monthHint(summary, summary && formatAmount(summary.previous_expenses, cur))}
        />
        <StatCard
          label={`Netto ${monthLabel}`}
          value={summary ? formatAmount(summary.net, cur) : EMPTY}
          hint={
            summary
              ? summary.uncategorized_count > 0
                ? `${summary.uncategorized_count} verrichting(en) zonder categorie`
                : "Interne overschrijvingen tellen niet mee."
              : NO_DATA
          }
        />
      </div>

      {shown.length > 0 ? (
        <section className="card">
          <h2>Rekeningen</h2>
          <table className="table">
            <thead>
              <tr>
                <th>Rekening</th>
                <th>Nummer</th>
                <th className="num">Verrichtingen</th>
                <th className="num">Laatst bekend saldo</th>
                <th>Op</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((a) => (
                <tr key={a.id}>
                  <td>{a.name ?? "Rekening"}</td>
                  <td>{a.iban_masked}</td>
                  <td className="num">{a.transaction_count}</td>
                  <td className="num">
                    {a.last_balance ? formatAmount(a.last_balance, a.currency) : EMPTY}
                  </td>
                  <td>{a.last_balance_date ? formatDate(a.last_balance_date) : EMPTY}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}
    </>
  );
}
