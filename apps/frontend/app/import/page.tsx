import type { Metadata } from "next";

import { ImportPage } from "@/features/imports/ImportPage";

export const metadata: Metadata = { title: "Import – FinanceOS" };

export default function Page() {
  return (
    <>
      <header className="page-header">
        <h1>Import</h1>
      </header>
      <ImportPage />
    </>
  );
}
