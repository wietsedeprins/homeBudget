import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { CurrentUserContext } from "@/components/CurrentUser";
import { account, household, savingsAccount } from "@/tests/fixtures";

import { type AccountsApi, AccountsPage, parseThreshold } from "./AccountsPage";

describe("AccountsPage", () => {
  it("wijzigt naam, soort en zichtbaarheid van een rekening", async () => {
    const api = {
      accounts: vi.fn().mockResolvedValue([account(), savingsAccount]),
      update: vi.fn().mockResolvedValue(account({ name: "Dagelijks" })),
      members: vi.fn().mockResolvedValue(household.members),
      remove: vi.fn(),
    } satisfies AccountsApi;
    render(<AccountsPage api={api} />);
    const form = await screen.findByRole("form", {
      name: "Rekening Zichtrekening",
    });
    expect(
      within(form).getByText("€ 1.250,00 op 15/12/2026"),
    ).toBeInTheDocument();
    const save = within(form).getByRole("button", { name: "Opslaan" });
    expect(save).toBeDisabled();

    fireEvent.change(within(form).getByLabelText("Naam"), {
      target: { value: " Dagelijks " },
    });
    fireEvent.change(within(form).getByLabelText("Soort"), {
      target: { value: "joint" },
    });
    fireEvent.click(within(form).getByLabelText("Verbergen in analyses"));
    fireEvent.click(save);
    await waitFor(() =>
      expect(api.update).toHaveBeenCalledWith(1, {
        name: "Dagelijks",
        kind: "joint",
        is_hidden: true,
        low_balance_threshold: null,
        owner_member_id: null,
      }),
    );
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Dagelijks opgeslagen.",
    );
    expect(api.accounts).toHaveBeenCalledTimes(2);
  });

  it("stelt de waarschuwingsdrempel in en weigert ongeldige invoer", async () => {
    const api = {
      accounts: vi
        .fn()
        .mockResolvedValue([account({ low_balance_threshold: "200.00" })]),
      update: vi.fn().mockResolvedValue(account()),
      members: vi.fn().mockResolvedValue([]),
      remove: vi.fn(),
    } satisfies AccountsApi;
    render(<AccountsPage api={api} />);
    const form = await screen.findByRole("form", {
      name: "Rekening Zichtrekening",
    });
    const input = within(form).getByLabelText("Waarschuwen onder (€)");
    expect(input).toHaveValue("200,00");
    const save = within(form).getByRole("button", { name: "Opslaan" });

    fireEvent.change(input, { target: { value: "abc" } });
    expect(within(form).getByRole("alert")).toHaveTextContent(
      "Ongeldige drempel",
    );
    expect(save).toBeDisabled();

    fireEvent.change(input, { target: { value: "-500" } });
    fireEvent.click(save);
    await waitFor(() =>
      expect(api.update).toHaveBeenCalledWith(
        1,
        expect.objectContaining({ low_balance_threshold: "-500.00" }),
      ),
    );
  });

  it("zet drempelinvoer om naar een decimale string", () => {
    expect(parseThreshold("")).toBeNull();
    expect(parseThreshold("250,5")).toBe("250.50");
    expect(parseThreshold("1.250,00")).toBe("1250.00");
    expect(parseThreshold("-0")).toBe("0.00");
    expect(parseThreshold("12,345")).toBeUndefined();
  });

  it("koppelt een rekening aan een gezinslid (niet bij een gezamenlijke rekening)", async () => {
    const api = {
      accounts: vi.fn().mockResolvedValue([account()]),
      update: vi.fn().mockResolvedValue(account({ owner_member_id: 2 })),
      members: vi.fn().mockResolvedValue(household.members),
      remove: vi.fn(),
    } satisfies AccountsApi;
    render(<AccountsPage api={api} />);
    const form = await screen.findByRole("form", { name: "Rekening Zichtrekening" });
    const owner = within(form).getByLabelText("Gezinslid");
    await waitFor(() => expect(owner).toBeEnabled());
    fireEvent.change(owner, { target: { value: "2" } });
    fireEvent.click(within(form).getByRole("button", { name: "Opslaan" }));
    await waitFor(() =>
      expect(api.update).toHaveBeenCalledWith(1, expect.objectContaining({ owner_member_id: 2 })),
    );
    fireEvent.change(within(form).getByLabelText("Soort"), { target: { value: "joint" } });
    expect(owner).toBeDisabled();
    expect(owner).toHaveDisplayValue("Hele gezin");
  });

  it("verwijdert een rekening pas na het wachtwoord", async () => {
    const api = {
      accounts: vi.fn().mockResolvedValue([account()]),
      update: vi.fn(),
      members: vi.fn().mockResolvedValue([]),
      remove: vi
        .fn()
        .mockRejectedValueOnce(new Error("Wachtwoord onjuist."))
        .mockResolvedValueOnce({ transactions: 3, accounts: 1, imports: 1 }),
    } satisfies AccountsApi;
    render(<AccountsPage api={api} />);
    const form = await screen.findByRole("form", {
      name: "Rekening Zichtrekening verwijderen",
    });
    const button = within(form).getByRole("button", { name: "Definitief verwijderen" });
    expect(button).toBeDisabled();
    fireEvent.change(within(form).getByLabelText("Wachtwoord"), { target: { value: "fout" } });
    fireEvent.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent("Wachtwoord onjuist.");
    fireEvent.click(button);
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Zichtrekening verwijderd (3 verrichtingen).",
    );
    expect(api.remove).toHaveBeenLastCalledWith(1, "fout");
  });

  it("toont een lege staat zonder rekeningen", async () => {
    render(
      <AccountsPage
        api={{
          accounts: vi.fn().mockResolvedValue([]),
          update: vi.fn(),
          members: vi.fn().mockResolvedValue([]),
          remove: vi.fn(),
        }}
      />,
    );
    expect(await screen.findByText(/Nog geen rekeningen/)).toBeInTheDocument();
  });

  it("laat de eigenaar een rekening privé maken en verbergt beheeracties voor leden", async () => {
    const own = account({ owner_member_id: 1 });
    const api = {
      accounts: vi.fn().mockResolvedValue([own]),
      update: vi.fn().mockResolvedValue(account({ visibility: "private" })),
      members: vi.fn().mockResolvedValue(household.members),
      remove: vi.fn(),
    } satisfies AccountsApi;
    render(
      <CurrentUserContext.Provider
        value={{
          setup_required: false,
          authenticated: true,
          username: "an",
          role: "member",
          member_id: 1,
        }}
      >
        <AccountsPage api={api} />
      </CurrentUserContext.Provider>,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Privé maken" }));
    await waitFor(() =>
      expect(api.update).toHaveBeenCalledWith(1, { visibility: "private" }),
    );
    expect(screen.queryByText("Rekening verwijderen")).toBeNull();
  });
});
