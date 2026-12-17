import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { account, opportunityReport, savingsAccount } from "@/tests/fixtures";

import { type OpportunitiesApi, OpportunitiesPage } from "./OpportunitiesPage";

function makeApi() {
  return {
    accounts: vi.fn().mockResolvedValue([account(), savingsAccount]),
    load: vi.fn().mockResolvedValue(opportunityReport()),
    dismiss: vi.fn().mockResolvedValue({ updated: 1 }),
    restore: vi.fn().mockResolvedValue({ updated: 1 }),
  } satisfies OpportunitiesApi;
}

describe("OpportunitiesPage", () => {
  it("toont het totaal, de kansen en de onderbouwing", async () => {
    render(<OpportunitiesPage api={makeApi()} />);
    expect(await screen.findByText("€ 768,00")).toBeInTheDocument();
    expect(screen.getByText(/berekend op 01\/01\/2026 – 31\/12\/2026/)).toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Besparingskansen" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(within(items[0]).getByText("€ 720,00 per jaar")).toBeInTheDocument();
    expect(within(items[0]).getByText("€ 60,00 per maand")).toBeInTheDocument();
    expect(within(items[0]).getByText("Waarschijnlijk")).toBeInTheDocument();
    expect(within(items[0]).getByText("€ 120,00")).toBeInTheDocument();
    expect(within(items[1]).getByText("Hoge zekerheid")).toBeInTheDocument();
    expect(within(items[2]).getByText("Bedrag hangt af van je keuze")).toBeInTheDocument();
    expect(screen.getByText(/Laatst geïmporteerde gegevens/)).toBeInTheDocument();
  });

  it("verbergt en zet kansen terug", async () => {
    const api = makeApi();
    render(<OpportunitiesPage api={api} />);
    const list = await screen.findByRole("list", { name: "Besparingskansen" });
    fireEvent.click(within(list).getAllByRole("button", { name: "Verbergen" })[0]);
    await waitFor(() => expect(api.dismiss).toHaveBeenCalledWith("category:6:2026-12"));
    await waitFor(() => expect(api.load).toHaveBeenCalledTimes(2));

    fireEvent.click(screen.getByLabelText("Verborgen kansen tonen (1)"));
    const hidden = screen.getByRole("list", { name: "Verborgen kansen" });
    fireEvent.click(within(hidden).getByRole("button", { name: "Terugzetten" }));
    await waitFor(() => expect(api.restore).toHaveBeenCalledWith("overlap:abc"));
  });

  it("filtert per rekening", async () => {
    const api = makeApi();
    render(<OpportunitiesPage api={api} />);
    const select = await screen.findByLabelText("Rekeningen");
    await screen.findByRole("option", { name: "Spaarrekeningen" });
    fireEvent.change(select, { target: { value: "account:2" } });
    await waitFor(() => expect(api.load).toHaveBeenLastCalledWith("account:2"));
  });

  it("toont een lege staat zonder gegevens", async () => {
    const api = makeApi();
    api.load.mockResolvedValue(
      opportunityReport({ opportunities: [], period_start: null, period_end: null, total_yearly: "0.00" }),
    );
    render(<OpportunitiesPage api={api} />);
    expect(await screen.findByText(/Nog geen gegevens/)).toBeInTheDocument();
  });
});
