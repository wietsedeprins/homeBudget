import { BackendStatus } from "@/components/BackendStatus";
import { Overview } from "@/features/overview/Overview";

export default function OverviewPage() {
  return (
    <>
      <header className="page-header">
        <h1>Overzicht</h1>
        <BackendStatus />
      </header>
      <Overview />
    </>
  );
}
