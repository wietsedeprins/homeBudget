import type { Metadata } from "next";
import { Suspense } from "react";

import { TransactionsPage } from "@/features/transactions/TransactionsPage";

export const metadata: Metadata = { title: "Transacties – FinanceOS" };

export default function Page() {
  return (
    <>
      <header className="page-header">
        <h1>Transacties</h1>
      </header>
      <Suspense>
        <TransactionsPage />
      </Suspense>
    </>
  );
}
