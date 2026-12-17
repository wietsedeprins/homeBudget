import type { Metadata } from "next";

import { RecurringPage } from "@/features/recurring/RecurringPage";

export const metadata: Metadata = { title: "Abonnementen – FinanceOS" };

export default function Page() {
  return (
    <>
      <header className="page-header">
        <h1>Abonnementen en terugkerende betalingen</h1>
      </header>
      <RecurringPage />
    </>
  );
}
