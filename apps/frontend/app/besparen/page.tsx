import type { Metadata } from "next";

import { OpportunitiesPage } from "@/features/opportunities/OpportunitiesPage";

export const metadata: Metadata = { title: "Besparen – FinanceOS" };

export default function Page() {
  return (
    <>
      <header className="page-header">
        <h1>Besparen</h1>
      </header>
      <OpportunitiesPage />
    </>
  );
}
