"use client";

import { useState } from "react";

import { Empty, ErrorAlert } from "@/components/ui";
import {
  fetchSystemStatus,
  type JobRun,
  runBackup,
  runImportScan,
  runRestoreTest,
  type SystemStatus,
} from "@/lib/api";
import { formatBytes, formatDateTime } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

export type SystemApi = {
  status: () => Promise<SystemStatus>;
  scan: () => Promise<JobRun>;
  backup: () => Promise<JobRun>;
  restoreTest: () => Promise<JobRun>;
};

const DEFAULT_API: SystemApi = {
  status: () => fetchSystemStatus(),
  scan: runImportScan,
  backup: runBackup,
  restoreTest: runRestoreTest,
};

const STATUS_LABELS: Record<JobRun["status"], string> = {
  running: "Bezig",
  ok: "Geslaagd",
  failed: "Mislukt",
};
const STATUS_BADGE: Record<JobRun["status"], string> = {
  running: "badge-muted",
  ok: "badge-ok",
  failed: "badge-over",
};

function RunLine({ run, empty }: { run: JobRun | null; empty: string }) {
  if (!run) return <span className="muted">{empty}</span>;
  return (
    <span>
      <span className={`badge ${STATUS_BADGE[run.status]}`}>{STATUS_LABELS[run.status]}</span>{" "}
      {formatDateTime(run.started_at)}
      {run.message ? <> – {run.message}</> : null}
    </span>
  );
}

export function SystemPage({ api = DEFAULT_API }: { api?: SystemApi }) {
  const status = useLoad(api.status);
  const [busy, setBusy] = useState<string | null>(null);
  const [result, setResult] = useState<JobRun | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run(name: string, action: () => Promise<JobRun>) {
    setBusy(name);
    setError(null);
    setResult(null);
    try {
      setResult(await action());
      status.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Uitvoeren mislukt.");
    } finally {
      setBusy(null);
    }
  }

  const s = status.data;
  return (
    <div className="stack">
      <ErrorAlert message={status.error ?? error} />
      {result ? (
        <p className={`alert ${result.status === "ok" ? "alert-ok" : "alert-error"}`} role="status">
          {result.label}: {result.message || STATUS_LABELS[result.status]}
        </p>
      ) : null}
      {!s ? (
        status.loading ? <p role="status">Laden…</p> : null
      ) : (
        <>
          {!s.scheduler_enabled ? (
            <p className="alert alert-error">
              Geplande taken staan uit (FINANCEOS_SCHEDULER). Importdetectie, controles en
              back-ups gebeuren dan enkel met de knoppen hieronder.
            </p>
          ) : null}
          <section className="card">
            <div className="card-header">
              <h2>Importdetectie</h2>
              <button
                type="button"
                className="secondary small"
                disabled={busy !== null}
                onClick={() => void run("scan", api.scan)}
              >
                {busy === "scan" ? "Bezig…" : "Nu scannen"}
              </button>
            </div>
            <dl className="kv">
              <dt>Status</dt>
              <dd>
                {s.auto_import && s.scheduler_enabled
                  ? `Aan: elke ${s.import_scan_minutes} minuten`
                  : "Uit"}
              </dd>
              <dt>Map</dt>
              <dd>
                <code>data/imports</code>{" "}
                <span className="muted">(in de container {s.import_dir})</span>
              </dd>
              <dt>Laatste scan</dt>
              <dd>
                <RunLine run={s.last_import_scan} empty="Nog niet gescand" />
              </dd>
              <dt>Laatste import</dt>
              <dd>{s.last_import_at ? formatDateTime(s.last_import_at) : "Nog geen import"}</dd>
            </dl>
            <p className="hint">
              Zet een KBC-export (CSV) in de map <code>data/imports</code>; FinanceOS leest nieuwe
              bestanden automatisch in en meldt het resultaat bij Meldingen. Een bestand wordt
              nooit twee keer ingelezen.
            </p>
          </section>

          <section className="card">
            <div className="card-header">
              <h2>Back-ups</h2>
              <div className="actions">
                <button
                  type="button"
                  className="secondary small"
                  disabled={busy !== null || !s.backups.configured}
                  onClick={() => void run("backup", api.backup)}
                >
                  {busy === "backup" ? "Bezig…" : "Nu back-up maken"}
                </button>
                <button
                  type="button"
                  className="secondary small"
                  disabled={busy !== null || s.backups.files.length === 0}
                  onClick={() => void run("restore", api.restoreTest)}
                >
                  {busy === "restore" ? "Bezig…" : "Hersteltest uitvoeren"}
                </button>
              </div>
            </div>
            {!s.backups.configured ? (
              <p className="alert alert-error">
                Back-ups zijn niet ingesteld. Zet <code>FINANCEOS_BACKUP_PASSPHRASE</code> (minstens
                16 tekens) in <code>.env</code> en herstart met <code>docker compose up -d</code>.
                Bewaar de wachtwoordzin ook in je wachtwoordbeheerder: zonder kan niemand de
                back-ups openen.
              </p>
            ) : null}
            <dl className="kv">
              <dt>Schema</dt>
              <dd>
                Elke {s.backups.interval_hours} uur, de laatste {s.backups.keep} bewaard; hersteltest
                elke {s.backups.restore_test_days} dagen
              </dd>
              <dt>Laatste back-up</dt>
              <dd>
                <RunLine run={s.backups.last_backup} empty="Nog geen back-up" />
              </dd>
              <dt>Laatste hersteltest</dt>
              <dd>
                <RunLine run={s.backups.last_restore_test} empty="Nog niet getest" />
              </dd>
            </dl>
            {s.backups.files.length === 0 ? (
              <Empty>Nog geen back-upbestanden in data/backups.</Empty>
            ) : (
              <table className="table" aria-label="Back-upbestanden">
                <thead>
                  <tr>
                    <th>Bestand</th>
                    <th>Gemaakt</th>
                    <th className="num">Grootte</th>
                  </tr>
                </thead>
                <tbody>
                  {s.backups.files.map((f) => (
                    <tr key={f.name}>
                      <td>
                        <code>{f.name}</code>
                      </td>
                      <td>{formatDateTime(f.created_at)}</td>
                      <td className="num">{formatBytes(f.size)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <p className="hint">
              Versleuteld met AES-256-GCM. Herstellen kan enkel via de terminal:{" "}
              <code>docker compose exec -it backend python -m app.cli restore /data/backups/&lt;bestand&gt;</code>
              . Kopieer de back-ups ook naar een externe schijf.
            </p>
          </section>

          <section className="card">
            <h2>Recente taken</h2>
            {s.recent_jobs.length === 0 ? (
              <Empty>Nog geen taken uitgevoerd.</Empty>
            ) : (
              <table className="table">
                <thead>
                  <tr>
                    <th>Taak</th>
                    <th>Gestart</th>
                    <th>Resultaat</th>
                  </tr>
                </thead>
                <tbody>
                  {s.recent_jobs.map((j) => (
                    <tr key={j.id}>
                      <td>{j.label}</td>
                      <td>{formatDateTime(j.started_at)}</td>
                      <td>
                        <span className={`badge ${STATUS_BADGE[j.status]}`}>
                          {STATUS_LABELS[j.status]}
                        </span>{" "}
                        {j.message}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </>
      )}
    </div>
  );
}
