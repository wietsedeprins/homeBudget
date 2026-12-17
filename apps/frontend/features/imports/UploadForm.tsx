"use client";

import { type FormEvent, useState } from "react";

import { type ImportRecord, uploadImport } from "@/lib/api";

import { IssueList } from "./IssueList";

type Props = {
  onImported?: (record: ImportRecord) => void;
  upload?: (file: File) => Promise<ImportRecord>;
};

const defaultUpload = (file: File) => uploadImport(file);

export function UploadForm({ onImported, upload = defaultUpload }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ImportRecord | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const record = await upload(file);
      setResult(record);
      onImported?.(record);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload mislukt");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h2>KBC CSV-bestand importeren</h2>
      <p className="hint">
        Download je verrichtingen in KBC Touch als CSV en kies het bestand hieronder. Je
        KBC-inloggegevens zijn nooit nodig. Een bestand opnieuw importeren is veilig: dubbele
        verrichtingen worden overgeslagen.
      </p>
      <form onSubmit={handleSubmit} className="upload-form">
        <label>
          <span className="sr-only">CSV-bestand</span>
          <input
            type="file"
            accept=".csv,text/csv"
            aria-label="CSV-bestand"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </label>
        <button type="submit" disabled={!file || busy}>
          {busy ? "Bezig met importeren…" : "Importeren"}
        </button>
      </form>

      {error ? (
        <p className="alert alert-error" role="alert">
          {error}
        </p>
      ) : null}

      {result ? (
        <div role="status" className={`alert alert-${result.status === "completed" ? "ok" : "error"}`}>
          {result.status === "completed" ? (
            <p>
              <strong>Import geslaagd.</strong> {result.rows_imported} nieuwe verrichting(en),{" "}
              {result.rows_duplicate} al aanwezig.
            </p>
          ) : (
            <p>
              <strong>Import geweigerd.</strong> Er is niets opgeslagen. Los de fouten op of
              controleer of dit een KBC-export is.
            </p>
          )}
          <IssueList title="Fouten" issues={result.errors} kind="error" />
          <IssueList title="Waarschuwingen" issues={result.warnings} kind="warning" />
        </div>
      ) : null}
    </section>
  );
}
