import type { Metadata } from "next";

import { ForecastPage } from "@/features/forecast/ForecastPage";

export const metadata: Metadata = { title: "Cashflow – FinanceOS" };

export default function Page() {
  return (
    <>
      <header className="page-header">
        <h1>Cashflow</h1>
      </header>
      <ForecastPage />
    </>
  );
}
