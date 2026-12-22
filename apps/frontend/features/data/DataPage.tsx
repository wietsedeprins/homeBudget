"use client";

import { type FormEvent, useState } from "react";

import { useIsAdmin } from "@/components/CurrentUser";
import { AccountScopeSelect } from "@/components/AccountScopeSelect";
import { ErrorAlert } from "@/components/ui";
import {
  type Account,
  type AccountScope,
  type DeleteResult,
  exportUrl,
  fetchAccounts,
  WIPE_CONFIRM_TEXT,
  wipeBankData,
} from "@/lib/api";
import { useLoad } from "@/lib/useLoad";

export type DataApi = {
  accounts: () => Promise<Account[]>;
  wipe: (password: string) => Promise<DeleteResult>;
};

const DEFAULT_API: DataApi = {
  accounts: () => fetchAccounts(),
  wipe: wipeBankData,
};

/** Gegevensbeheer: exporteren en alle bankgegevens wissen (Sprint 8). */
export function DataPage({ api = DEFAULT_API }: { api?: DataApi }) {
  const accounts = useLoad(api.accounts);
  const isAdmin = useIsAdmin();
  return (
    <div className="stack">
      <p className="muted">
        Je gegevens blijven lokaal op deze computer. Hier exporteer je ze of wis
        je ze volledig. Eén import ongedaan maken kan bij Import, één rekening
        verwijderen bij Rekeningen. Niets hiervan verandert iets bij de bank.
      </p>
      <ErrorAlert message={accounts.error} />
      <ExportCard accounts={accounts.data ?? []} />
      {isAdmin ? (
        <WipeCard wipe={api.wipe} onWiped={accounts.reload} />
      ) : (
        <p className="muted">Alles wissen kan enkel een beheerder van het gezin.</p>
      )}
    </div>
  );
}

function ExportCard({ accounts }: { accounts: Account[] }) {
  const [scope, setScope] = useState<AccountScope>("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const invalid = from !== "" && to !== "" && from > to;
  const href = exportUrl({ scope, date_from: from || undefined, date_to: to || undefined });
  return (
    <section className="card">
      <h2>Verrichtingen exporteren</h2>
      <p className="muted">
        CSV-bestand (puntkomma, decimale komma) dat je in Excel of Numbers kan
        openen, met datum, rekening, omschrijving, bedrag en categorie. Leeg
        laten = alles. Bewaar het bestand veilig: het bevat je rekeningnummers.
      </p>
      <div className="form-row">
        <AccountScopeSelect accounts={accounts} value={scope} onChange={setScope} />
        <label>
          Vanaf
          <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
        </label>
        <label>
          Tot en met
          <input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        </label>
        {invalid ? (
          <span className="alert alert-error" role="alert">
            De begindatum ligt na de einddatum.
          </span>
        ) : (
          <a className="button primary" href={href} download>
            CSV downloaden
          </a>
        )}
      </div>
    </section>
  );
}

function WipeCard({
  wipe,
  onWiped,
}: {
  wipe: DataApi["wipe"];
  onWiped: () => void;
}) {
  const [password, setPassword] = useState("");
  const [confirmText, setConfirmText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const ready = password !== "" && confirmText === WIPE_CONFIRM_TEXT && !busy;

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const result = await wipe(password);
      setDone(
        `Alles gewist: ${result.transactions} verrichtingen, ${result.accounts} rekeningen ` +
          `en ${result.imports} imports.`,
      );
      setPassword("");
      setConfirmText("");
      onWiped();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Wissen mislukt.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h2>Alle bankgegevens wissen</h2>
      <p className="muted">
        Verwijdert alle rekeningen, verrichtingen, imports, terugkerende
        betalingen, rapporten en meldingen uit FinanceOS. Je login,
        categorieën, regels, budgetten, spaardoelen en gezinsleden blijven
        bewaard. Bestaande back-ups in <code>data/backups</code> en je
        CSV-bestanden in <code>data/imports</code> worden niet gewist; verwijder
        die zelf als je alles kwijt wil.
      </p>
      <ErrorAlert message={error} />
      {done ? (
        <p className="alert alert-ok" role="status">
          {done}
        </p>
      ) : null}
      <form className="form-row" aria-label="Alles wissen" onSubmit={(e) => void onSubmit(e)}>
        <label>
          Wachtwoord
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        <label>
          Typ {WIPE_CONFIRM_TEXT}
          <input
            value={confirmText}
            autoComplete="off"
            onChange={(e) => setConfirmText(e.target.value)}
          />
        </label>
        <button type="submit" className="danger" disabled={!ready}>
          Alles wissen
        </button>
      </form>
    </section>
  );
}
