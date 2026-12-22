import type { Metadata } from "next";

import { LegalPage } from "@/features/legal/LegalPage";

export const metadata: Metadata = { title: "Privacyverklaring – FinanceOS" };

export default function Page() {
  return <LegalPage kind="privacy" />;
}
