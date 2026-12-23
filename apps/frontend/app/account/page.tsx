import type { Metadata } from "next";

import { AccountPage } from "@/features/account/AccountPage";

export const metadata: Metadata = { title: "Account – FinanceOS" };

export default function Page() {
  return <AccountPage />;
}
