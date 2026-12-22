import type { Metadata } from "next";
import { Suspense } from "react";

import { ResetPasswordPage } from "@/features/public/PublicPages";

export const metadata: Metadata = { title: "Nieuw wachtwoord – FinanceOS" };

export default function Page() {
  return (
    <Suspense>
      <ResetPasswordPage />
    </Suspense>
  );
}
