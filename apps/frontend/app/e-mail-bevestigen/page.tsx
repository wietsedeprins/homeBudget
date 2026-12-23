import type { Metadata } from "next";
import { Suspense } from "react";

import { VerifyEmailPage } from "@/features/public/PublicPages";

export const metadata: Metadata = { title: "E-mail bevestigen – FinanceOS" };

export default function Page() {
  return (
    <Suspense>
      <VerifyEmailPage />
    </Suspense>
  );
}
