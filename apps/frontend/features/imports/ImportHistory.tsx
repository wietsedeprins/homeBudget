"use client";

import { useEffect, useState } from "react";

import { useIsAdmin } from "@/components/CurrentUser";
import { type DeleteResult, fetchImports, type ImportRecord, undoImport } from "@/lib/api";
import { formatDate } from "@/lib/money";

type Props = {
  refreshKey?: number;
  load?: () => Promise<ImportRecord[]>;
  undo?: (id: number) => Promise<DeleteResult>;
  confirm?: (message: string) => boolean;
};

// Stabiele referenties: een inline default zou de effect-afhankelijkheid elke render wijzigen.
const defaultLoad = () => fetchImports();
const defaultConfirm = (message: string) => window.confirm(message);

export function ImportHistory({
  refreshKey = 0,
  load = defaultLoad,
  undo = undoImport,
  confirm = defaultConfirm,
}: Props) {
  const [records, setRecords] = useState<ImportRecord[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  const isAdmin = useIsAdmin();

  async function onUndo(record: ImportRecord) {
    const question =
      record.status === "completed"
        ? `Import "${record.filename}" ongedaan maken? De ${record.rows_imported} nieuwe ` +
          "verrichtingen van deze import worden verwijderd (niet bij de bank). Je kan het " +
          "bestand daarna opnieuw importeren."
        : `Mislukte import "${record.filename}" uit de geschiedenis verwijderen?`;
    if (!confirm(question)) return;
    setError(null);
    setDone(null);
    try {
      const result = await undo(record.id);
      setDone(
        record.status === "completed"
          ? `Import ongedaan gemaakt: ${result.transactions} verrichtingen verwijderd` +
              (result.accounts ? `, ${result.accounts} lege rekening(en) verwijderd.` : ".")
          : "Mislukte import verwijderd.",
      );
      setTick((t) => t + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ongedaan maken mislukt.");
    }
  }

  useEffect(() => {
    let active = true;
    load()
      .then((r) => active && setRecords(r))
      .catch(() => active && setError("Importgeschiedenis kon niet geladen worden"));
    return () => {
      active = false;
    };
  }, [load, refreshKey, tick]);

  return (
    <section className="card">
      <h2>Importgeschiedenis</h2>
      {error ? (
        <p className="alert alert-error" role="alert">
          {error}
        </p>
      ) : null}
      {done ? (
        <p className="alert alert-ok" role="status">
          {done}
        </p>
      ) : null}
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
              <th />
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
                <td>
                  {isAdmin ? (
                  <button
                    type="button"
                    className="small secondary"
                    aria-label={`${r.status === "completed" ? "Ongedaan maken" : "Verwijderen"}: ${r.filename}`}
                    onClick={() => void onUndo(r)}
                  >
                    {r.status === "completed" ? "Ongedaan maken" : "Verwijderen"}
                  </button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </section>
  );
}
