import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { type InvitationApi, InvitationPage } from "./InvitationPage";

let search = new URLSearchParams("token=inv_fictief");
vi.mock("next/navigation", () => ({ useSearchParams: () => search }));

function makeApi(): InvitationApi {
  return {
    info: vi.fn().mockResolvedValue({ household_name: "Gezin Fictief", role: "member" }),
    accept: vi.fn().mockResolvedValue({ authenticated: true }),
    done: vi.fn(),
  };
}

function fill(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

describe("InvitationPage", () => {
  it("maakt een account aan via de uitnodiging", async () => {
    search = new URLSearchParams("token=inv_fictief");
    const api = makeApi();
    render(<InvitationPage api={api} />);
    expect(await screen.findByText("Gezin Fictief")).toBeInTheDocument();
    fill("Gebruikersnaam", " lid ");
    fill("Wachtwoord", "fictief-wachtwoord-123");
    fill("Herhaal wachtwoord", "fictief-wachtwoord-123");
    fireEvent.click(screen.getByRole("button", { name: "Account aanmaken" }));
    await waitFor(() =>
      expect(api.accept).toHaveBeenCalledWith({
        token: "inv_fictief",
        username: "lid",
        password: "fictief-wachtwoord-123",
      }),
    );
    expect(api.done).toHaveBeenCalled();
  });

  it("weigert verschillende wachtwoorden", async () => {
    search = new URLSearchParams("token=inv_fictief");
    const api = makeApi();
    render(<InvitationPage api={api} />);
    await screen.findByText("Gezin Fictief");
    fill("Gebruikersnaam", "lid");
    fill("Wachtwoord", "fictief-wachtwoord-123");
    fill("Herhaal wachtwoord", "iets-anders-123456");
    fireEvent.click(screen.getByRole("button", { name: "Account aanmaken" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("komen niet overeen");
    expect(api.accept).not.toHaveBeenCalled();
  });

  it("meldt een ongeldige uitnodiging", async () => {
    search = new URLSearchParams("");
    render(<InvitationPage api={makeApi()} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Geen uitnodiging");
  });
});
