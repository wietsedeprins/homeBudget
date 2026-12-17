import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { account, forecastReport, savingsAccount } from "@/tests/fixtures";

import { type ForecastApi, ForecastPage } from "./ForecastPage";

function makeApi(report = forecastReport()) {
  return {
    accounts: vi.fn().mockResolvedValue([account(), savingsAccount]),
    load: vi.fn().mockResolvedValue(report),
  } satisfies ForecastApi;
}

describe("ForecastPage", () => {
  it("toont vertrekpunt, laagste punt, opbouw en waarschuwing", async () => {
    render(<ForecastPage api={makeApi()} />);
    expect(await screen.findByText("Saldo op 30/11/2026")).toBeInTheDocument();
    expect(screen.getAllByText("€ 6.000,00").length).toBeGreaterThan(0);
    expect(screen.getByText("Verwacht op 24/12/2026")).toBeInTheDocument();
    expect(screen.getByText("Over 30 dagen")).toBeInTheDocument();
    expect(screen.getByRole("complementary", { name: "Over deze gegevens" })).toHaveTextContent(
      "Laatste import: gegevens t.e.m. 30/11/2026.",
    );

    const warnings = screen.getByRole("list", { name: "Waarschuwingen" });
    expect(warnings).toHaveTextContent(
      "Zichtrekening dreigt vanaf 09/12/2026 onder € 0,00 te zakken (laagste verwachte saldo -€ 157,99).",
    );

    const build = screen.getByRole("table", {
      name: "Opbouw van de voorspelling",
    });
    expect(within(build).getByText("-€ 917,99")).toBeInTheDocument();
    expect(within(build).getByText("-€ 300,00")).toBeInTheDocument();
    expect(within(build).getAllByText("€ 7.282,01")).toHaveLength(1);

    const perAccount = screen.getByRole("table", {
      name: "Voorspelling per rekening",
    });
    expect(within(perAccount).getByText("Let op")).toBeInTheDocument();

    const events = screen.getByRole("table", {
      name: "Verwachte vaste bedragen",
    });
    expect(within(events).getAllByRole("row")).toHaveLength(4);
    expect(within(events).getByText("€ 2.500,00")).toHaveClass("amount-pos");
    expect(
      screen.getByText(/Niet meegeteld: Derde rekening/),
    ).toBeInTheDocument();
  });

  it("laadt opnieuw bij een andere periode of rekening", async () => {
    const api = makeApi();
    render(<ForecastPage api={api} />);
    await screen.findByText("Saldo op 30/11/2026");
    expect(api.load).toHaveBeenLastCalledWith(90, "");
    fireEvent.change(screen.getByLabelText("Periode"), {
      target: { value: "30" },
    });
    await waitFor(() => expect(api.load).toHaveBeenLastCalledWith(30, ""));
    fireEvent.change(screen.getByLabelText("Rekeningen"), {
      target: { value: "account:2" },
    });
    await waitFor(() =>
      expect(api.load).toHaveBeenLastCalledWith(30, "account:2"),
    );
  });

  it("meldt verouderde gegevens en geen waarschuwingen", async () => {
    render(
      <ForecastPage
        api={makeApi(forecastReport({ is_stale: true, warnings: [] }))}
      />,
    );
    expect(
      await screen.findByText(/importeer recente gegevens/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Geen enkele rekening zakt/)).toBeInTheDocument();
  });

  it("toont een lege staat zonder gegevens", async () => {
    const empty = forecastReport({
      start_date: null,
      end_date: null,
      lowest_date: null,
      points: [],
      accounts: [],
      events: [],
      warnings: [],
      skipped: [],
    });
    render(<ForecastPage api={makeApi(empty)} />);
    expect(await screen.findByText(/Nog geen gegevens/)).toBeInTheDocument();
  });
});
