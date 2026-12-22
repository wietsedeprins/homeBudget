import type { Metadata } from "next";
import { Suspense } from "react";

import { ForgotPasswordPage } from "@/features/public/PublicPages";

export const metadata: Metadata = { title: "Wachtwoord vergeten – FinanceOS" };

export default function Page() {
  return (
    <Suspense>
      <ForgotPasswordPage />
    </Suspense>
  );
}
