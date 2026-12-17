import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Account } from "@/lib/api";

import { OverviewData, totalBalance } from "./OverviewData";

const account = (over: Partial<Account>): Account => ({
  id: 1,
  name: "Zichtrekening",
  iban_masked: "BE** **** **** 7034",
  currency: "EUR",
  provider: "kbc_csv",
  transaction_count: 5,
  last_balance: "2519.55",
  last_balance_date: "2026-12-02",
  ...over,
});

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
      });
    render(<OverviewData load={load} />);
    expect(await screen.findByText("BE** **** **** 7034")).toBeInTheDocument();
    expect(screen.getAllByText("€ 2.519,55")).toHaveLength(2);
    expect(screen.getByRole("complementary")).toHaveTextContent(
      "Laatste import: 17/12/2026, gegevens t.e.m. 02/12/2026.",
    );
  });

  it("meldt wanneer de backend niet bereikbaar is", async () => {
    render(<OverviewData load={() => Promise.reject(new Error("offline"))} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Draait de backend?");
  });
});
