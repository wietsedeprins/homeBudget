"use client";

import { useState } from "react";

import { AccountScopeSelect } from "@/components/AccountScopeSelect";
import { type Account, type AccountScope, fetchAccounts } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";

import { DashboardPanels } from "./DashboardPanels";
import { OverviewData } from "./OverviewData";

const loadAccounts = () => fetchAccounts();

/** Overzicht met rekeningkeuze; de keuze geldt voor alle kaarten en grafieken. */
export function Overview({ accounts = loadAccounts }: { accounts?: () => Promise<Account[]> }) {
  const list = useLoad(accounts);
  const [scope, setScope] = useState<AccountScope>("");
  return (
    <>
      <AccountScopeSelect accounts={list.data ?? []} value={scope} onChange={setScope} />
      <OverviewData scope={scope} />
      <DashboardPanels scope={scope} />
    </>
  );
}
