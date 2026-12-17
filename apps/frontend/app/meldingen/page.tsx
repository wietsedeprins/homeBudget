import type { Metadata } from "next";

import { NotificationsPage } from "@/features/notifications/NotificationsPage";

export const metadata: Metadata = { title: "Meldingen – FinanceOS" };

export default function Page() {
  return (
    <>
      <header className="page-header">
        <h1>Meldingen</h1>
      </header>
      <NotificationsPage />
    </>
  );
}
