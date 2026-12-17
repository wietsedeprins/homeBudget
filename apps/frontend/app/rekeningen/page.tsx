import type { Metadata } from "next";

import { AccountsPage } from "@/features/accounts/AccountsPage";

export const metadata: Metadata = { title: "Rekeningen – FinanceOS" };

export default function Page() {
  return (
    <>
      <header className="page-header">
        <h1>Rekeningen</h1>
      </header>
      <AccountsPage />
    </>
  );
}
