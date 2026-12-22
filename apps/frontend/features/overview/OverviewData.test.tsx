import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Account, MonthlySummary } from "@/lib/api";

import { OverviewData, totalBalance } from "./OverviewData";

const account = (over: Partial<Account>): Account => ({
  id: 1,
  name: "Zichtrekening",
  iban_masked: "BE** **** **** 7034",
  currency: "EUR",
  kind: "checking",
  is_hidden: false,
  low_balance_threshold: null,
  provider: "kbc_csv",
  transaction_count: 5,
  last_balance: "2519.55",
  last_balance_date: "2026-12-02",
  owner_member_id: null,
  visibility: "shared",
  ...over,
});

const summary: MonthlySummary = {
  month: "2026-12-01",
  currency: "EUR",
  income: "2500.00",
  expenses: "925.30",
  net: "1574.70",
  transfers: "0.00",
  transaction_count: 8,
  uncategorized_count: 2,
  previous_month: "2026-11-01",
  previous_income: "2400.00",
  previous_expenses: "80.00",
  categories: [],
  data: { first_transaction_date: "2026-11-25", last_transaction_date: "2026-12-28", last_import_at: null },
};

describe("totalBalance", () => {
  it("telt exact op", () => {
    expect(totalBalance([account({}), account({ id: 2, last_balance: "0.10" })])).toBe("€ 2.519,65");
  });

  it("telt geen verschillende munteenheden op", () => {
    expect(totalBalance([account({}), account({ id: 2, currency: "USD" })])).toBeNull();
  });

  it("geeft null zonder saldi", () => {
    expect(totalBalance([account({ last_balance: null })])).toBeNull();
  });
});

describe("OverviewData", () => {
  it("toont rekeningen en de datum van de laatste import", async () => {
    const load = () =>
      Promise.resolve({
        accounts: [account({})],
        imports: [
          {
            id: 1,
            filename: "a.csv",
            status: "completed" as const,
            period_start: "2026-11-28",
            period_end: "2026-12-02",
            rows_total: 5,
            rows_imported: 5,
            rows_duplicate: 0,
            rows_error: 0,
            errors: [],
            warnings: [],
            created_at: "2026-12-17T10:00:00Z",
          },
        ],
        summary,
      });
    render(<OverviewData load={load} />);
    expect(await screen.findByText("BE** **** **** 7034")).toBeInTheDocument();
    expect(screen.getAllByText("€ 2.519,55")).toHaveLength(2);
    expect(screen.getByRole("complementary")).toHaveTextContent(
      "Laatste import: 17/12/2026, gegevens t.e.m. 28/12/2026.",
    );
    expect(screen.getByText("Inkomsten december 2026 (t.e.m. 28/12)")).toBeInTheDocument();
    expect(screen.getByText("€ 2.500,00")).toBeInTheDocument();
    expect(screen.getByText("€ 925,30")).toBeInTheDocument();
    expect(screen.getByText("€ 1.574,70")).toBeInTheDocument();
    expect(screen.getByText("Vorige maand: € 2.400,00")).toBeInTheDocument();
    expect(screen.getByText("2 verrichting(en) zonder categorie")).toBeInTheDocument();
  });

  it("vermeldt rekeningen zonder saldo-informatie", async () => {
    const load = () =>
      Promise.resolve({
        accounts: [account({}), account({ id: 2, last_balance: null })],
        imports: [],
        summary: null,
      });
    render(<OverviewData load={load} />);
    expect(
      await screen.findByText(/1 rekening\(en\) zonder saldo-informatie niet meegeteld/),
    ).toBeInTheDocument();
  });

  it("toont geen bedragen voor een maand zonder verrichtingen", async () => {
    const load = () =>
      Promise.resolve({ accounts: [], imports: [], summary: { ...summary, transaction_count: 0 } });
    render(<OverviewData load={load} />);
    expect(await screen.findByText("Inkomsten deze maand")).toBeInTheDocument();
    expect(screen.getAllByText("—")).toHaveLength(4);
  });

  it("meldt wanneer de backend niet bereikbaar is", async () => {
    render(<OverviewData load={() => Promise.reject(new Error("offline"))} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Draait de backend?");
  });
});
