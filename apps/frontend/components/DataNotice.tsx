/**
 * Verplichte melding: FinanceOS toont geïmporteerde gegevens, geen live KBC-saldo.
 */
export function DataNotice({ lastImport }: { lastImport: string | null }) {
  return (
    <aside className="notice" aria-label="Over deze gegevens">
      <strong>Laatst geïmporteerde gegevens, geen live KBC-saldo.</strong>{" "}
      {lastImport ? `Laatste import: ${lastImport}.` : "Er is nog geen import uitgevoerd."}
    </aside>
  );
}
