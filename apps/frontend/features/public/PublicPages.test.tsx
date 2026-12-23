import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { PublicInfo } from "@/lib/api";

import {
  ForgotPasswordPage,
  type PublicApi,
  RegisterPage,
  ResetPasswordPage,
  VerifyEmailPage,
} from "./PublicPages";

let search = new URLSearchParams();
vi.mock("next/navigation", () => ({ useSearchParams: () => search }));

const INFO: PublicInfo = {
  public: true,
  registration_open: true,
  billing: true,
  trial_days: 30,
  operator_name: "Fictieve Uitbater",
  contact_email: "info@example.test",
  plans: [
    { code: "basis", name: "Basis", price_month: "3.00", currency: "EUR", max_users: 2, max_accounts: 4 },
    { code: "plus", name: "Plus", price_month: "6.00", currency: "EUR", max_users: 6, max_accounts: null },
  ],
};

function makeApi(info: PublicInfo = INFO): PublicApi {
  const ok = (message: string) => vi.fn().mockResolvedValue({ message });
  return {
    info: vi.fn().mockResolvedValue(info),
    register: ok("Bevestig je e-mailadres via de link die we je stuurden."),
    verify: ok("Je e-mailadres is bevestigd."),
    resend: ok("Als het adres bij ons bekend is, ontvang je zo een e-mail."),
    forgot: ok("Als het adres bij ons bekend is, ontvang je zo een e-mail."),
    reset: ok("Je wachtwoord is gewijzigd."),
  };
}

function fill(label: RegExp, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

describe("RegisterPage", () => {
  it("registreert een nieuw gezin met proefperiode en plannen", async () => {
    const api = makeApi();
    render(<RegisterPage api={api} />);
    expect(await screen.findByText(/proefperiode van 30 dagen/)).toBeInTheDocument();
    expect(screen.getByText(/Basis: € 3,00 per maand/)).toBeInTheDocument();
    fill(/Naam van het gezin/, " Gezin Fictief ");
    fill(/Gebruikersnaam/, "jan");
    fill(/E-mailadres/, "jan@example.test");
    fill(/^Wachtwoord/, "fictief-wachtwoord-123");
    fill(/Herhaal/, "fictief-wachtwoord-123");
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Gezin aanmaken" }));
    expect(await screen.findByText(/Bevestig je e-mailadres/)).toBeInTheDocument();
    expect(api.register).toHaveBeenCalledWith({
      household_name: "Gezin Fictief",
      username: "jan",
      email: "jan@example.test",
      password: "fictief-wachtwoord-123",
      accept_terms: true,
    });
  });

  it("meldt dat registreren gesloten is", async () => {
    render(<RegisterPage api={makeApi({ ...INFO, registration_open: false })} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("niet mogelijk");
  });
});

describe("VerifyEmailPage", () => {
  it("bevestigt het adres één keer met het token uit de link", async () => {
    search = new URLSearchParams("token=ver_fictief");
    const api = makeApi();
    render(<VerifyEmailPage api={api} />);
    expect(await screen.findByText(/is bevestigd/)).toBeInTheDocument();
    expect(api.verify).toHaveBeenCalledTimes(1);
    expect(api.verify).toHaveBeenCalledWith("ver_fictief");
  });
});

describe("wachtwoordherstel", () => {
  it("vraagt een herstellink aan", async () => {
    const api = makeApi();
    render(<ForgotPasswordPage api={api} />);
    fill(/E-mailadres/, " jan@example.test ");
    fireEvent.click(screen.getByRole("button", { name: "Link sturen" }));
    expect(await screen.findByText(/ontvang je zo een e-mail/)).toBeInTheDocument();
    expect(api.forgot).toHaveBeenCalledWith("jan@example.test");
  });

  it("kiest een nieuw wachtwoord en controleert de herhaling", async () => {
    search = new URLSearchParams("token=rst_fictief");
    const api = makeApi();
    render(<ResetPasswordPage api={api} />);
    fill(/Nieuw wachtwoord/, "nieuw-fictief-wachtwoord");
    fill(/Herhaal/, "iets-anders");
    fireEvent.click(screen.getByRole("button", { name: "Wachtwoord opslaan" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("komen niet overeen");
    fill(/Herhaal/, "nieuw-fictief-wachtwoord");
    fireEvent.click(screen.getByRole("button", { name: "Wachtwoord opslaan" }));
    await waitFor(() =>
      expect(api.reset).toHaveBeenCalledWith("rst_fictief", "nieuw-fictief-wachtwoord"),
    );
  });
});
