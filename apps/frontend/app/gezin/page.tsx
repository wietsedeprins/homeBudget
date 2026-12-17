import type { Metadata } from "next";

import { HouseholdPage } from "@/features/household/HouseholdPage";

export const metadata: Metadata = { title: "Gezin – FinanceOS" };

export default function Page() {
  return (
    <>
      <header className="page-header">
        <h1>Gezin</h1>
      </header>
      <HouseholdPage />
    </>
  );
}
