import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { type AuthStatus, NOTIFICATIONS_CHANGED_EVENT, UNAUTHORIZED_EVENT } from "@/lib/api";

import { AuthGate } from "./AuthGate";

vi.mock("next/navigation", () => ({ usePathname: () => "/" }));

const OUT: AuthStatus = { setup_required: false, authenticated: false, username: null };
const IN: AuthStatus = { setup_required: false, authenticated: true, username: "wietse" };

function makeApi(initial: AuthStatus) {
  return {
    status: vi.fn().mockResolvedValue(initial),
    login: vi.fn().mockResolvedValue(IN),
    setup: vi.fn().mockResolvedValue(IN),
    logout: vi.fn().mockResolvedValue(undefined),
  };
}

function fill(label: RegExp, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

describe("AuthGate", () => {
  it("toont de app pas na aanmelden", async () => {
    const api = makeApi(OUT);
    render(<AuthGate api={api}>geheime inhoud</AuthGate>);
    expect(await screen.findByRole("button", { name: "Aanmelden" })).toBeInTheDocument();
    expect(screen.queryByText("geheime inhoud")).not.toBeInTheDocument();
    fill(/Gebruikersnaam/, " wietse ");
    fill(/^Wachtwoord/, "correct-horse-battery");
    fireEvent.click(screen.getByRole("button", { name: "Aanmelden" }));
    expect(await screen.findByText("geheime inhoud")).toBeInTheDocument();
    expect(api.login).toHaveBeenCalledWith({ username: "wietse", password: "correct-horse-battery" });
  });

  it("vraagt bij de eerste start een account aan te maken en controleert de herhaling", async () => {
    const api = makeApi({ ...OUT, setup_required: true });
    render(<AuthGate api={api}>inhoud</AuthGate>);
    expect(await screen.findByText(/niet je KBC-login/)).toBeInTheDocument();
    fill(/Gebruikersnaam/, "wietse");
    fill(/^Wachtwoord/, "correct-horse-battery");
    fill(/Herhaal/, "iets-anders-123");
    fireEvent.click(screen.getByRole("button", { name: "Account aanmaken" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("komen niet overeen");
    expect(api.setup).not.toHaveBeenCalled();
  });

  it("toont de foutmelding van de server", async () => {
    const api = makeApi(OUT);
    api.login.mockRejectedValue(new Error("Gebruikersnaam of wachtwoord onjuist."));
    render(<AuthGate api={api}>inhoud</AuthGate>);
    await screen.findByLabelText(/Gebruikersnaam/);
    fill(/Gebruikersnaam/, "x");
    fill(/^Wachtwoord/, "y");
    fireEvent.click(screen.getByRole("button", { name: "Aanmelden" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("onjuist");
  });

  it("controleert opnieuw bij een verlopen sessie en kan afmelden", async () => {
    const api = makeApi(IN);
    render(<AuthGate api={api}>inhoud</AuthGate>);
    expect(await screen.findByText("inhoud")).toBeInTheDocument();
    api.status.mockResolvedValue(OUT);
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    expect(await screen.findByRole("button", { name: "Aanmelden" })).toBeInTheDocument();

    api.status.mockResolvedValue(IN);
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    fireEvent.click(await screen.findByRole("button", { name: "Afmelden" }));
    await waitFor(() => expect(api.logout).toHaveBeenCalled());
  });

  it("toont het aantal ongelezen meldingen en werkt het bij", async () => {
    const unread = vi.fn().mockResolvedValue(2);
    render(<AuthGate api={{ ...makeApi(IN), unread }}>inhoud</AuthGate>);
    expect(await screen.findByLabelText("2 ongelezen")).toBeInTheDocument();
    unread.mockResolvedValue(0);
    window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED_EVENT));
    await waitFor(() => expect(screen.queryByLabelText(/ongelezen/)).not.toBeInTheDocument());
  });

  it("vraagt geen meldingen op zonder aanmelding", async () => {
    const unread = vi.fn().mockResolvedValue(2);
    render(<AuthGate api={{ ...makeApi(OUT), unread }}>inhoud</AuthGate>);
    await screen.findByRole("button", { name: "Aanmelden" });
    expect(unread).not.toHaveBeenCalled();
  });

  it("meldt een onbereikbare backend", async () => {
    const api = makeApi(OUT);
    api.status.mockRejectedValue(new TypeError("fetch failed"));
    render(<AuthGate api={api}>inhoud</AuthGate>);
    expect(await screen.findByRole("alert")).toHaveTextContent("niet bereikbaar");
  });

  it("vraagt een tweede stap als tweestapsverificatie aan staat", async () => {
    const api = {
      ...makeApi({ ...OUT, registration_open: true }),
      totp: vi.fn().mockResolvedValue(IN),
    };
    api.login.mockResolvedValue({ ...OUT, two_factor_pending: true, challenge: "tfa_fictief" });
    render(<AuthGate api={api}>geheime inhoud</AuthGate>);
    expect(await screen.findByRole("link", { name: "Nieuw gezin registreren" })).toBeInTheDocument();
    fill(/Gebruikersnaam/, "wietse");
    fill(/^Wachtwoord/, "correct-horse-battery");
    fireEvent.click(screen.getByRole("button", { name: "Aanmelden" }));
    expect(await screen.findByText(/authenticator-app/)).toBeInTheDocument();
    expect(screen.queryByText("geheime inhoud")).not.toBeInTheDocument();
    fill(/^Code/, " 123456 ");
    fireEvent.click(screen.getByRole("button", { name: "Bevestigen" }));
    expect(await screen.findByText("geheime inhoud")).toBeInTheDocument();
    expect(api.totp).toHaveBeenCalledWith("tfa_fictief", "123456");
  });

  it("meldt alleen-lezen en verplichte tweestapsverificatie", async () => {
    const api = makeApi({ ...IN, read_only: true, two_factor_setup_required: true });
    render(<AuthGate api={api}>inhoud</AuthGate>);
    expect(await screen.findByText(/abonnement is verlopen/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Nu instellen" })).toHaveAttribute("href", "/account");
  });
});
