import type { Metadata } from "next";
import { Suspense } from "react";

import { RegisterPage } from "@/features/public/PublicPages";

export const metadata: Metadata = { title: "Registreren – FinanceOS" };

export default function Page() {
  return (
    <Suspense>
      <RegisterPage />
    </Suspense>
  );
}
