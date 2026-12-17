"use client";

import { useEffect, useState } from "react";

import { fetchImports, type ImportRecord } from "@/lib/api";
import { formatDate } from "@/lib/money";

type Props = { refreshKey?: number; load?: () => Promise<ImportRecord[]> };

// Stabiele referentie: een inline default zou de effect-afhankelijkheid elke render wijzigen.
const defaultLoad = () => fetchImports();

export function ImportHistory({ refreshKey = 0, load = defaultLoad }: Props) {
  const [records, setRecords] = useState<ImportRecord[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    load()
      .then((r) => active && setRecords(r))
      .catch(() => active && setError("Importgeschiedenis kon niet geladen worden"));
    return () => {
      active = false;
    };
  }, [load, refreshKey]);

  return (
    <section className="card">
      <h2>Importgeschiedenis</h2>
      {error ? <p className="alert alert-error">{error}</p> : null}
      {records === null && !error ? <p className="hint">Laden…</p> : null}
      {records?.length === 0 ? <p className="hint">Nog geen imports.</p> : null}
      {records && records.length > 0 ? (
        <table className="table">
          <thead>
            <tr>
              <th>Datum</th>
              <th>Bestand</th>
              <th>Periode</th>
              <th>Status</th>
              <th className="num">Nieuw</th>
              <th className="num">Dubbel</th>
              <th className="num">Fouten</th>
            </tr>
          </thead>
          <tbody>
            {records.map((r) => (
              <tr key={r.id}>
                <td>{formatDate(r.created_at)}</td>
                <td>{r.filename}</td>
                <td>
                  {r.period_start && r.period_end
                    ? `${formatDate(r.period_start)} – ${formatDate(r.period_end)}`
                    : "—"}
                </td>
                <td>
                  <span className={`badge badge-${r.status}`}>
                    {r.status === "completed" ? "Geslaagd" : "Mislukt"}
                  </span>
                </td>
                <td className="num">{r.rows_imported}</td>
                <td className="num">{r.rows_duplicate}</td>
                <td className="num">{r.status === "failed" ? r.errors.length : 0}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </section>
  );
}
