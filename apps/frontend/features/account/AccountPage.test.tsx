import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { AccountInfo } from "@/lib/api";

import { type AccountApi, AccountPage } from "./AccountPage";

const ACCOUNT: AccountInfo = {
  username: "jan",
  email: "jan@example.test",
  email_verified: true,
  two_factor_enabled: false,
  recovery_codes_left: 0,
};

function makeApi(account: AccountInfo = ACCOUNT): AccountApi {
  return {
    load: vi.fn().mockResolvedValue(account),
    changeEmail: vi.fn().mockResolvedValue({ ...account, email_verified: false }),
    changePassword: vi.fn().mockResolvedValue(account),
    setup: vi.fn().mockResolvedValue({
      secret: "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP",
      otpauth_uri: "otpauth://totp/FinanceOS:jan?secret=FICTIEF",
    }),
    enable: vi.fn().mockResolvedValue({ recovery_codes: ["abcd-efgh", "jkmn-pqrs"] }),
    disable: vi.fn().mockResolvedValue(account),
    renew: vi.fn().mockResolvedValue({ recovery_codes: ["tuvw-xyz2"] }),
  };
}

describe("AccountPage", () => {
  it("schakelt tweestapsverificatie in en toont de herstelcodes", async () => {
    const api = makeApi();
    render(<AccountPage api={api} />);
    await screen.findByText(/Beveilig je account/);
    fireEvent.change(screen.getAllByLabelText(/Huidig wachtwoord/)[0], {
      target: { value: "fictief-wachtwoord-123" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Instellen" }));
    expect(await screen.findByText("JBSW Y3DP EHPK 3PXP JBSW Y3DP EHPK 3PXP")).toBeInTheDocument();
    expect(api.setup).toHaveBeenCalledWith("fictief-wachtwoord-123");
    fireEvent.change(screen.getByLabelText(/Code uit je authenticator-app/), {
      target: { value: "123456" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Bevestigen en inschakelen" }));
    expect(await screen.findByText("abcd-efgh")).toBeInTheDocument();
    expect(api.enable).toHaveBeenCalledWith("123456");
  });

  it("schakelt uit met wachtwoord en code", async () => {
    const api = makeApi({ ...ACCOUNT, two_factor_enabled: true, recovery_codes_left: 8 });
    render(<AccountPage api={api} />);
    expect(await screen.findByText(/Nog 8 herstelcode/)).toBeInTheDocument();
    fireEvent.change(screen.getAllByLabelText(/Huidig wachtwoord/)[0], {
      target: { value: "fictief-wachtwoord-123" },
    });
    fireEvent.change(screen.getByLabelText(/Code uit je authenticator-app/), {
      target: { value: "654321" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Uitschakelen" }));
    await waitFor(() =>
      expect(api.disable).toHaveBeenCalledWith("fictief-wachtwoord-123", "654321"),
    );
  });

  it("wijzigt het e-mailadres", async () => {
    const api = makeApi();
    render(<AccountPage api={api} />);
    const email = await screen.findByLabelText("E-mailadres");
    fireEvent.change(email, { target: { value: "nieuw@example.test" } });
    fireEvent.change(screen.getAllByLabelText(/Huidig wachtwoord/)[1], {
      target: { value: "fictief-wachtwoord-123" },
    });
    fireEvent.click(screen.getByRole("button", { name: "E-mailadres opslaan" }));
    expect(await screen.findByText(/Bevestig het nieuwe adres/)).toBeInTheDocument();
    expect(api.changeEmail).toHaveBeenCalledWith("nieuw@example.test", "fictief-wachtwoord-123");
  });
});
