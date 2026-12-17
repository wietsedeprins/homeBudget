import { BackendStatus } from "@/components/BackendStatus";
import { DashboardPanels } from "@/features/overview/DashboardPanels";
import { OverviewData } from "@/features/overview/OverviewData";

export default function OverviewPage() {
  return (
    <>
      <header className="page-header">
        <h1>Overzicht</h1>
        <BackendStatus />
      </header>
      <OverviewData />
      <DashboardPanels />
    </>
  );
}
