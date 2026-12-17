import type { Metadata } from "next";

import { DataPage } from "@/features/data/DataPage";

export const metadata: Metadata = { title: "Gegevens – FinanceOS" };

export default function Page() {
  return (
    <>
      <header className="page-header">
        <h1>Gegevens</h1>
      </header>
      <DataPage />
    </>
  );
}
