"use client";

import Link from "next/link";
import { useState } from "react";

import { AccountScopeSelect } from "@/components/AccountScopeSelect";
import { DataNotice } from "@/components/DataNotice";
import { StatCard } from "@/components/StatCard";
import { Empty, ErrorAlert } from "@/components/ui";
import {
  type Account,
  type AccountScope,
  fetchAccounts,
  fetchForecast,
  type ForecastHorizon,
  type ForecastReport,
} from "@/lib/api";
import { formatAmount, formatDate } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

import { ForecastChart } from "./ForecastChart";

export type ForecastApi = {
  accounts: () => Promise<Account[]>;
  load: (days: ForecastHorizon, scope: AccountScope) => Promise<ForecastReport>;
};

const DEFAULT_API: ForecastApi = {
  accounts: () => fetchAccounts(),
  load: (days, scope) => fetchForecast(days, scope),
};

const HORIZONS: ForecastHorizon[] = [30, 60, 90];

export function ForecastPage({ api = DEFAULT_API }: { api?: ForecastApi }) {
  const accounts = useLoad(api.accounts);
  const [scope, setScope] = useState<AccountScope>("");
  const [days, setDays] = useState<ForecastHorizon>(90);
  const report = useLoad(() => api.load(days, scope), `${days}|${scope}`);
  const data = report.data;
  const cur = data?.currency ?? "EUR";
  const single = data?.accounts.length === 1 ? data.accounts[0] : null;

  return (
    <div className="stack">
      <DataNotice
        lastImport={
          data?.start_date ? `gegevens t.e.m. ${formatDate(data.start_date)}` : null
        }
      />
      <div className="toolbar">
        <AccountScopeSelect
          accounts={accounts.data ?? []}
          value={scope}
          onChange={setScope}
        />
        <label className="horizon-select">
          Periode
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value) as ForecastHorizon)}
          >
            {HORIZONS.map((h) => (
              <option key={h} value={h}>
                {h} dagen
              </option>
            ))}
          </select>
        </label>
      </div>
      <ErrorAlert message={report.error ?? accounts.error} />

      {data && !data.start_date ? (
        <Empty>
          {data.skipped.length > 0
            ? "Geen saldo gevonden in de geïmporteerde gegevens van deze rekening(en)."
            : "Nog geen gegevens: importeer eerst een KBC CSV-bestand."}
        </Empty>
      ) : null}

      {data?.start_date && data.end_date && data.lowest_date ? (
        <>
          {data.is_stale ? (
            <p className="alert alert-warning" role="status">
              Je recentste saldo is van {formatDate(data.start_date)}. De
              voorspelling start daar;{" "}
              <Link href="/import">importeer recente gegevens</Link> voor een
              betere voorspelling.
            </p>
          ) : null}

          {data.warnings.length > 0 ? (
            <ul
              className="alert alert-warning forecast-warnings"
              aria-label="Waarschuwingen"
            >
              {data.warnings.map((w) => (
                <li key={w.account_id}>
                  <strong>{w.account_label}</strong> dreigt vanaf{" "}
                  {formatDate(w.date)} onder{" "}
                  {formatAmount(w.threshold, w.currency)} te zakken (laagste
                  verwachte saldo {formatAmount(w.balance, w.currency)}).
                </li>
              ))}
            </ul>
          ) : (
            <p className="alert alert-ok" role="status">
              Geen enkele rekening zakt volgens de voorspelling onder haar
              drempel.
            </p>
          )}

          <div className="grid">
            <StatCard
              label="Vertrekpunt (laatst geïmporteerd)"
              value={formatAmount(data.start_balance, cur)}
              hint={`Saldo op ${formatDate(data.start_date)}`}
            />
            <StatCard
              label="Laagste punt"
              value={formatAmount(data.lowest_balance, cur)}
              hint={`Verwacht op ${formatDate(data.lowest_date)}`}
            />
            <StatCard
              label={`Over ${data.horizon_days} dagen`}
              value={formatAmount(data.end_balance, cur)}
              hint={`Verwacht saldo op ${formatDate(data.end_date)}`}
            />
          </div>

          <section className="card">
            <h2>Verwacht saldo – {data.scope_label}</h2>
            <ForecastChart
              points={data.points}
              threshold={single ? single.threshold : null}
            />
            <p className="muted">
              Een prognose, geen zekerheid. De berekening staat onderaan.
            </p>
          </section>

          <section className="card">
            <h2>Opbouw</h2>
            <table className="table" aria-label="Opbouw van de voorspelling">
              <tbody>
                <tr>
                  <td>Vertrekpunt</td>
                  <td className="num">
                    {formatAmount(data.start_balance, cur)}
                  </td>
                </tr>
                <tr>
                  <td>Verwachte inkomsten (terugkerend)</td>
                  <td className="num">
                    {formatAmount(data.expected_income, cur)}
                  </td>
                </tr>
                <tr>
                  <td>Vaste uitgaven (terugkerend)</td>
                  <td className="num">
                    {formatAmount(data.expected_fixed, cur)}
                  </td>
                </tr>
                <tr>
                  <td>Variabele uitgaven (gemiddelde)</td>
                  <td className="num">
                    {formatAmount(data.expected_variable, cur)}
                  </td>
                </tr>
                <tr>
                  <th>Verwacht saldo op {formatDate(data.end_date)}</th>
                  <th className="num">{formatAmount(data.end_balance, cur)}</th>
                </tr>
              </tbody>
            </table>
          </section>

          {data.accounts.length > 1 ? (
            <section className="card">
              <h2>Per rekening</h2>
              <table className="table" aria-label="Voorspelling per rekening">
                <thead>
                  <tr>
                    <th>Rekening</th>
                    <th className="num">Vertrekpunt</th>
                    <th className="num">Laagste punt</th>
                    <th className="num">Op {formatDate(data.end_date)}</th>
                    <th className="num">Drempel</th>
                  </tr>
                </thead>
                <tbody>
                  {data.accounts.map((a) => (
                    <tr key={a.account_id}>
                      <td>{a.label}</td>
                      <td className="num">
                        {formatAmount(a.start_balance, a.currency)}
                        <small className="muted">
                          {" "}
                          ({formatDate(a.start_date)})
                        </small>
                      </td>
                      <td className="num">
                        {formatAmount(a.lowest_balance, a.currency)}
                        <small className="muted">
                          {" "}
                          ({formatDate(a.lowest_date)})
                        </small>
                      </td>
                      <td className="num">
                        {formatAmount(a.end_balance, a.currency)}
                      </td>
                      <td className="num">
                        {formatAmount(a.threshold, a.currency)}
                        {a.below_threshold_date ? (
                          <span className="badge badge-warning"> Let op</span>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          ) : null}

          <section className="card">
            <h2>Verwachte vaste bedragen ({data.events.length})</h2>
            {data.events.length === 0 ? (
              <p className="muted">
                Geen terugkerende bedragen verwacht in deze periode.
              </p>
            ) : (
              <table className="table" aria-label="Verwachte vaste bedragen">
                <thead>
                  <tr>
                    <th>Datum</th>
                    <th>Omschrijving</th>
                    {data.accounts.length > 1 ? <th>Rekening</th> : null}
                    <th className="num">Bedrag</th>
                  </tr>
                </thead>
                <tbody>
                  {data.events.map((e) => (
                    <tr key={`${e.date}-${e.account_id}-${e.name}`}>
                      <td>{formatDate(e.date)}</td>
                      <td>{e.name}</td>
                      {data.accounts.length > 1 ? (
                        <td>{e.account_label}</td>
                      ) : null}
                      <td
                        className={`num amount ${e.amount.startsWith("-") ? "amount-neg" : "amount-pos"}`}
                      >
                        {formatAmount(e.amount, e.currency)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <p className="muted">
              Klopt een bedrag niet? Pas het aan of negeer het bij{" "}
              <Link href="/abonnementen">Abonnementen</Link>. De drempel per
              rekening stel je in bij <Link href="/rekeningen">Rekeningen</Link>
              .
            </p>
          </section>
        </>
      ) : null}

      {data && data.skipped.length > 0 ? (
        <p className="muted">
          Niet meegeteld:{" "}
          {data.skipped
            .map((s) => `${s.label} (${s.reason.replace(/\.$/, "")})`)
            .join(", ")}
          .
        </p>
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
