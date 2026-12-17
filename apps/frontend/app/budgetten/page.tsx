import type { Metadata } from "next";

import { BudgetsPage } from "@/features/budgets/BudgetsPage";

export const metadata: Metadata = { title: "Budgetten – FinanceOS" };

export default function Page() {
  return (
    <>
      <header className="page-header">
        <h1>Budgetten</h1>
      </header>
      <BudgetsPage />
    </>
  );
}
