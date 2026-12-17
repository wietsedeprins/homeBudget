import type { Metadata } from "next";

import { SavingsPage } from "@/features/savings/SavingsPage";

export const metadata: Metadata = { title: "Spaardoelen – FinanceOS" };

export default function Page() {
  return (
    <>
      <header className="page-header">
        <h1>Spaardoelen</h1>
      </header>
      <SavingsPage />
    </>
  );
}
