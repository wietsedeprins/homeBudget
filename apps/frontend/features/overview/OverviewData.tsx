"use client";

import { useEffect, useState } from "react";

import { DataNotice } from "@/components/DataNotice";
import { StatCard } from "@/components/StatCard";
import { type Account, fetchAccounts, fetchImports, type ImportRecord } from "@/lib/api";
import { formatAmount, formatCents, formatDate, sumAmounts } from "@/lib/money";

const EMPTY = "—";
const NO_DATA = "Nog geen gegevens: importeer eerst een KBC CSV-bestand.";
const SPRINT2 = "Beschikbaar zodra de rekenmotor klaar is (Sprint 2).";

export type OverviewSnapshot = { accounts: Account[]; imports: ImportRecord[] };

async function loadSnapshot(): Promise<OverviewSnapshot> {
  const [accounts, imports] = await Promise.all([fetchAccounts(), fetchImports()]);
  return { accounts, imports };
}

export function totalBalance(accounts: Account[]): string | null {
  const withBalance = accounts.filter((a) => a.last_balance !== null);
  if (withBalance.length === 0) return null;
  const currencies = new Set(withBalance.map((a) => a.currency));
  if (currencies.size !== 1) return null; // geen optelling over munteenheden heen
  const [currency] = currencies;
  return formatCents(sumAmounts(withBalance.map((a) => a.last_balance as string)), currency);
}

export function OverviewData({ load = loadSnapshot }: { load?: () => Promise<OverviewSnapshot> }) {
  const [data, setData] = useState<OverviewSnapshot | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    load()
      .then((d) => active && setData(d))
      .catch(() => active && setFailed(true));
    return () => {
      active = false;
    };
  }, [load]);

  const lastImport = data?.imports.find((i) => i.status === "completed") ?? null;
  const balance = data ? totalBalance(data.accounts) : null;

  return (
    <>
      <DataNotice
        lastImport={
          lastImport
            ? `${formatDate(lastImport.created_at)}` +
              (lastImport.period_end ? `, gegevens t.e.m. ${formatDate(lastImport.period_end)}` : "")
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
          hint={balance ? "Som van de laatst bekende saldi, geen live KBC-saldo." : NO_DATA}
        />
        <StatCard label="Inkomsten deze maand" value={EMPTY} hint={SPRINT2} />
        <StatCard label="Uitgaven deze maand" value={EMPTY} hint={SPRINT2} />
        <StatCard label="Netto deze maand" value={EMPTY} hint={SPRINT2} />
      </div>

      {data && data.accounts.length > 0 ? (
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
              {data.accounts.map((a) => (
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
