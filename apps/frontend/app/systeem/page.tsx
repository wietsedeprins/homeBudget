import type { Metadata } from "next";

import { SystemPage } from "@/features/system/SystemPage";

export const metadata: Metadata = { title: "Systeem – FinanceOS" };

export default function Page() {
  return (
    <>
      <header className="page-header">
        <h1>Systeem</h1>
      </header>
      <SystemPage />
    </>
  );
}
