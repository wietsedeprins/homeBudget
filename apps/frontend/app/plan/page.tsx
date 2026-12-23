import type { Metadata } from "next";
import { Suspense } from "react";

import { PlanPage } from "@/features/plan/PlanPage";

export const metadata: Metadata = { title: "Plan en betaling – FinanceOS" };

export default function Page() {
  return (
    <Suspense>
      <PlanPage />
    </Suspense>
  );
}
