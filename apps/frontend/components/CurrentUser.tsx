"use client";

import { createContext, useContext } from "react";

import type { AuthStatus } from "@/lib/api";

/** Aangemelde gebruiker (gezin, rol, gekoppeld gezinslid); null buiten de AuthGate. */
export const CurrentUserContext = createContext<AuthStatus | null>(null);

export function useCurrentUser(): AuthStatus | null {
  return useContext(CurrentUserContext);
}

/**
 * Beheerder van het gezin? Zonder gegevens (oudere backend, tests zonder AuthGate) toont de UI
 * alles; de backend weigert beheeracties van gewone leden hoe dan ook.
 */
export function useIsAdmin(): boolean {
  return useCurrentUser()?.role !== "member";
}
