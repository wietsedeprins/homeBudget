import type { Metadata } from "next";
import { Suspense } from "react";

import { InvitationPage } from "@/features/invitation/InvitationPage";

export const metadata: Metadata = { title: "Uitnodiging – FinanceOS" };

export default function Page() {
  return (
    <Suspense>
      <InvitationPage />
    </Suspense>
  );
}
