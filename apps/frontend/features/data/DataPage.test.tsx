import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { account, savingsAccount } from "@/tests/fixtures";

import { type DataApi, DataPage } from "./DataPage";

function setup(wipe: DataApi["wipe"] = vi.fn()) {
  const api = {
    accounts: vi.fn().mockResolvedValue([account(), savingsAccount]),
    wipe,
  } satisfies DataApi;
  render(<DataPage api={api} />);
  return api;
}

describe("DataPage", () => {
  it("bouwt de exportlink met rekening en periode", async () => {
    setup();
    const link = screen.getByRole("link", { name: "CSV downloaden" });
    expect(link).toHaveAttribute("href", "/api/backend/data/export/transactions");
    fireEvent.change(await screen.findByLabelText("Rekeningen"), {
      target: { value: "account:2" },
    });
    fireEvent.change(screen.getByLabelText("Vanaf"), { target: { value: "2026-01-01" } });
    fireEvent.change(screen.getByLabelText("Tot en met"), { target: { value: "2026-06-30" } });
    expect(screen.getByRole("link", { name: "CSV downloaden" })).toHaveAttribute(
      "href",
      "/api/backend/data/export/transactions?account_id=2&date_from=2026-01-01&date_to=2026-06-30",
    );
    fireEvent.change(screen.getByLabelText("Vanaf"), { target: { value: "2026-07-01" } });
    expect(screen.queryByRole("link", { name: "CSV downloaden" })).toBeNull();
    expect(screen.getByRole("alert")).toHaveTextContent("begindatum ligt na de einddatum");
  });

  it("wist pas met wachtwoord en de bevestigingstekst", async () => {
    const wipe = vi.fn().mockResolvedValue({ transactions: 120, accounts: 2, imports: 3 });
    const api = setup(wipe);
    const form = screen.getByRole("form", { name: "Alles wissen" });
    const button = within(form).getByRole("button", { name: "Alles wissen" });
    fireEvent.change(within(form).getByLabelText("Wachtwoord"), { target: { value: "geheim" } });
    fireEvent.change(within(form).getByLabelText("Typ ALLES WISSEN"), {
      target: { value: "alles wissen" },
    });
    expect(button).toBeDisabled();
    fireEvent.change(within(form).getByLabelText("Typ ALLES WISSEN"), {
      target: { value: "ALLES WISSEN" },
    });
    fireEvent.click(button);
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Alles gewist: 120 verrichtingen, 2 rekeningen en 3 imports.",
    );
    expect(wipe).toHaveBeenCalledWith("geheim");
    await waitFor(() => expect(api.accounts).toHaveBeenCalledTimes(2));
    expect(screen.getByText(/data\/backups/)).toBeInTheDocument();
  });

  it("toont een fout bij een verkeerd wachtwoord", async () => {
    setup(vi.fn().mockRejectedValue(new Error("Wachtwoord onjuist.")));
    const form = screen.getByRole("form", { name: "Alles wissen" });
    fireEvent.change(within(form).getByLabelText("Wachtwoord"), { target: { value: "x" } });
    fireEvent.change(within(form).getByLabelText("Typ ALLES WISSEN"), {
      target: { value: "ALLES WISSEN" },
    });
    fireEvent.click(within(form).getByRole("button", { name: "Alles wissen" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Wachtwoord onjuist.");
  });
});
