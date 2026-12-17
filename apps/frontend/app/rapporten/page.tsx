import type { Metadata } from "next";

import { ReportsPage } from "@/features/reports/ReportsPage";

export const metadata: Metadata = { title: "Rapporten – FinanceOS" };

export default async function Page({
  searchParams,
}: {
  searchParams: Promise<{ id?: string | string[] }>;
}) {
  const { id } = await searchParams;
  const parsed = typeof id === "string" ? Number.parseInt(id, 10) : Number.NaN;
  return (
    <>
      <header className="page-header">
        <h1>Rapporten</h1>
      </header>
      <ReportsPage initialId={Number.isFinite(parsed) ? parsed : undefined} />
    </>
  );
}
