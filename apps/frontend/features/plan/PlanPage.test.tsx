import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { CurrentUserContext } from "@/components/CurrentUser";
import type { AuthStatus, Billing } from "@/lib/api";

import { type PlanApi, PlanPage } from "./PlanPage";

let search = new URLSearchParams();
vi.mock("next/navigation", () => ({ useSearchParams: () => search }));

const PLANS = [
  { code: "basis", name: "Basis", price_month: "3.00", currency: "EUR", max_users: 2, max_accounts: 4 },
  { code: "plus", name: "Plus", price_month: "6.00", currency: "EUR", max_users: 6, max_accounts: null },
];
const TRIAL: Billing = {
  enabled: true,
  status: "trialing",
  read_only: false,
  plan: { code: "trial", name: "Proefperiode", price_month: "0.00", currency: "EUR", max_users: 6, max_accounts: null },
  trial_ends_at: "2027-01-21T10:00:00Z",
  current_period_end: null,
  access_until: "2027-01-28T10:00:00Z",
  users: 1,
  accounts: 2,
  plans: PLANS,
};

function makeApi(billing: Billing = TRIAL): PlanApi {
  return {
    load: vi.fn().mockResolvedValue(billing),
    checkout: vi.fn().mockResolvedValue({ checkout_url: "https://mollie.invalid/checkout/1" }),
    cancel: vi.fn().mockResolvedValue(undefined),
    redirect: vi.fn(),
  };
}

const MEMBER: AuthStatus = { setup_required: false, authenticated: true, username: "lid", role: "member" };

describe("PlanPage", () => {
  it("toont de proef en stuurt de beheerder naar Mollie", async () => {
    const api = makeApi();
    render(<PlanPage api={api} />);
    expect(await screen.findAllByText("Proefperiode", { selector: "dd" })).toHaveLength(2);
    expect(screen.getByText(/€ 6,00 per maand/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Kies Plus" }));
    await waitFor(() => expect(api.redirect).toHaveBeenCalledWith("https://mollie.invalid/checkout/1"));
    expect(api.checkout).toHaveBeenCalledWith("plus");
  });

  it("toont alleen-lezen en laat leden geen plan kiezen", async () => {
    const api = makeApi({ ...TRIAL, status: "expired", read_only: true });
    render(
      <CurrentUserContext.Provider value={MEMBER}>
        <PlanPage api={api} />
      </CurrentUserContext.Provider>,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("verlopen");
    expect(screen.queryByRole("button", { name: /Kies/ })).not.toBeInTheDocument();
  });

  it("meldt een gezin zonder abonnement", async () => {
    render(<PlanPage api={makeApi({ ...TRIAL, enabled: false, status: "free", plan: null, plans: [] })} />);
    expect(await screen.findByText(/geen abonnementen nodig/)).toBeInTheDocument();
  });
});
