import type { Metadata } from "next";
import type { ReactNode } from "react";

import { AuthGate } from "@/components/AuthGate";
import { EnvironmentBanner } from "@/components/EnvironmentBanner";

import "./globals.css";

export const metadata: Metadata = {
  title: "FinanceOS",
  description: "Persoonlijk financieel overzicht op basis van geïmporteerde KBC-gegevens",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="nl-BE">
      <body>
        <EnvironmentBanner />
        <AuthGate>{children}</AuthGate>
      </body>
    </html>
  );
}
