import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import {
  household,
  householdCategories,
  householdOverview,
  householdSplit,
} from "@/tests/fixtures";

import { type HouseholdApi, HouseholdPage } from "./HouseholdPage";

function makeApi(overrides: Partial<HouseholdApi> = {}): HouseholdApi {
  return {
    household: vi.fn().mockResolvedValue(household),
    overview: vi.fn().mockResolvedValue(householdOverview),
    categories: vi.fn().mockResolvedValue(householdCategories),
    split: vi.fn().mockResolvedValue(householdSplit),
    setMode: vi.fn().mockResolvedValue(household),
    create: vi.fn().mockResolvedValue(household),
    update: vi.fn().mockResolvedValue(household),
    remove: vi.fn().mockResolvedValue(household),
    addIban: vi.fn().mockResolvedValue(household),
    removeIban: vi.fn().mockResolvedValue(household),
    ...overrides,
  };
}

describe("HouseholdPage", () => {
  it("toont per persoon, de verdeling en de kosten per categorie", async () => {
    render(<HouseholdPage api={makeApi()} />);
    const an = await screen.findByRole("article", { name: "An" });
    expect(within(an).getByText("€ 3.000,00")).toBeInTheDocument();
    expect(screen.getByRole("article", { name: "Gezin samen" })).toBeInTheDocument();
    expect(screen.getByText(/Laatst geïmporteerde gegevens/)).toBeInTheDocument();

    const shares = screen.getByRole("table", { name: "Verdeling over de periode" });
    const bram = within(shares).getByText("Bram").closest("tr") as HTMLElement;
    expect(within(bram).getByText("-€ 100,00")).toHaveClass("negative");
    const anRow = within(shares).getByText("An").closest("tr") as HTMLElement;
    expect(within(anRow).getByText("+€ 100,00")).toBeInTheDocument();

    const cats = screen.getByRole("table", { name: "Gezinskosten per categorie" });
    const huur = within(cats).getByText("Huur").closest("tr") as HTMLElement;
    expect(within(huur).getAllByText("€ 2.000,00")).toHaveLength(2); // gezamenlijk + totaal
    expect(within(huur).getByText("—")).toBeInTheDocument(); // niets bij An
  });

  it("beheert gezinsleden, rekeningnummers en de verdeling", async () => {
    const api = makeApi();
    render(<HouseholdPage api={api} />);
    const add = await screen.findByRole("form", { name: "Gezinslid toevoegen" });
    fireEvent.change(within(add).getByLabelText("Naam"), { target: { value: " Cas " } });
    fireEvent.click(within(add).getByRole("button", { name: "Toevoegen" }));
    await waitFor(() => expect(api.create).toHaveBeenCalledWith({ name: "Cas" }));

    const link = screen.getByRole("form", { name: "Rekeningnummer voor An" });
    fireEvent.change(within(link).getByLabelText(/andere bank/), {
      target: { value: "BE21 0012 3456 7803" },
    });
    fireEvent.click(within(link).getByRole("button", { name: "Koppelen" }));
    await waitFor(() => expect(api.addIban).toHaveBeenCalledWith(1, "BE21 0012 3456 7803"));

    fireEvent.click(screen.getByRole("button", { name: "BE** **** **** 7803 verwijderen" }));
    await waitFor(() => expect(api.removeIban).toHaveBeenCalledWith(2, 5));

    fireEvent.change(screen.getByLabelText("Verdeling gezamenlijke kosten"), {
      target: { value: "fixed" },
    });
    await waitFor(() => expect(api.setMode).toHaveBeenCalledWith("fixed"));
    // na elke wijziging worden de analyses opnieuw geladen
    expect((api.split as ReturnType<typeof vi.fn>).mock.calls.length).toBeGreaterThan(1);
  });

  it("past afgesproken percentages aan bij de verdeling 'fixed'", async () => {
    const api = makeApi({
      household: vi.fn().mockResolvedValue({ ...household, split_mode: "fixed" }),
      update: vi.fn().mockRejectedValue(new Error("Ongeldige invoer.")),
    });
    render(<HouseholdPage api={api} />);
    const form = await screen.findByRole("form", { name: "Gezinslid An" });
    const input = within(form).getByLabelText("Aandeel (%)");
    expect(input).toHaveValue("60,00");
    fireEvent.change(input, { target: { value: "55,5" } });
    fireEvent.click(within(form).getByRole("button", { name: "Opslaan" }));
    await waitFor(() =>
      expect(api.update).toHaveBeenCalledWith(1, { name: "An", split_percent: "55.50" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("Ongeldige invoer.");
  });

  it("toont lege staten en opmerkingen", async () => {
    const api = makeApi({
      household: vi.fn().mockResolvedValue({ split_mode: "equal", members: [] }),
      overview: vi.fn().mockResolvedValue({
        ...householdOverview,
        month: null,
        groups: [],
        total: null,
        member_count: 0,
      }),
      split: vi.fn().mockResolvedValue({
        ...householdSplit,
        months: [],
        totals: [],
        notes: ["Voeg eerst gezinsleden toe."],
      }),
      categories: vi.fn().mockResolvedValue({ ...householdCategories, categories: [] }),
    });
    render(<HouseholdPage api={api} />);
    expect(await screen.findByText("Nog geen gezinsleden.")).toBeInTheDocument();
    expect(await screen.findByText("Voeg eerst gezinsleden toe.")).toBeInTheDocument();
    expect(screen.getByText(/importeer eerst een KBC CSV-bestand/)).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Gezinskosten per categorie" })).toBeNull();
  });
});
