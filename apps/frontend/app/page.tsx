import { BackendStatus } from "@/components/BackendStatus";
import { DataNotice } from "@/components/DataNotice";
import { StatCard } from "@/components/StatCard";

const EMPTY = "—";
const NO_DATA = "Nog geen gegevens: importeer eerst een KBC CSV-bestand.";

export default function OverviewPage() {
  return (
    <>
      <header className="page-header">
        <h1>Overzicht</h1>
        <BackendStatus />
      </header>

      <DataNotice lastImport={null} />

      <div className="grid">
        <StatCard label="Saldo (laatst geïmporteerd)" value={EMPTY} hint={NO_DATA} />
        <StatCard label="Inkomsten deze maand" value={EMPTY} hint={NO_DATA} />
        <StatCard label="Uitgaven deze maand" value={EMPTY} hint={NO_DATA} />
        <StatCard label="Netto deze maand" value={EMPTY} hint={NO_DATA} />
      </div>
    </>
  );
}
