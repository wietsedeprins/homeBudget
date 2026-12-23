import type { Metadata } from "next";

import { LegalPage } from "@/features/legal/LegalPage";

export const metadata: Metadata = { title: "Gebruiksvoorwaarden – FinanceOS" };

export default function Page() {
  return <LegalPage kind="voorwaarden" />;
}
