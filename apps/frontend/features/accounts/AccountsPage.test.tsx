import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { account, savingsAccount } from "@/tests/fixtures";

import { type AccountsApi, AccountsPage, parseThreshold } from "./AccountsPage";

describe("AccountsPage", () => {
  it("wijzigt naam, soort en zichtbaarheid van een rekening", async () => {
    const api = {
      accounts: vi.fn().mockResolvedValue([account(), savingsAccount]),
      update: vi.fn().mockResolvedValue(account({ name: "Dagelijks" })),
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

  it("toont een lege staat zonder rekeningen", async () => {
    render(
      <AccountsPage
        api={{ accounts: vi.fn().mockResolvedValue([]), update: vi.fn() }}
      />,
    );
    expect(await screen.findByText(/Nog geen rekeningen/)).toBeInTheDocument();
  });
});
