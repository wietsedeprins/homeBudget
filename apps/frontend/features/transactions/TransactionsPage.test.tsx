import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { accounts, categories, transaction } from "@/tests/fixtures";

import { type TransactionsApi, TransactionsPage } from "./TransactionsPage";

let search = new URLSearchParams();
vi.mock("next/navigation", () => ({ useSearchParams: () => search }));

function makeApi(): TransactionsApi & { transactions: ReturnType<typeof vi.fn>; setCategory: ReturnType<typeof vi.fn> } {
  return {
    transactions: vi.fn().mockResolvedValue({
      items: [transaction(), transaction({ id: 2, amount: "2650.00", counterparty: "Werkgever Voorbeeld", category_id: null, category_source: null })],
      total: 2,
      limit: 50,
      offset: 0,
    }),
    categories: vi.fn().mockResolvedValue(categories),
    accounts: vi.fn().mockResolvedValue(accounts),
    setCategory: vi.fn().mockResolvedValue(transaction()),
  };
}

describe("TransactionsPage", () => {
  it("toont verrichtingen en past filters toe", async () => {
    search = new URLSearchParams("category_id=1");
    const api = makeApi();
    render(<TransactionsPage api={api} />);
    expect(await screen.findByText("Supermarkt Voorbeeld")).toBeInTheDocument();
    expect(screen.getByText("2 verrichting(en)")).toBeInTheDocument();
    expect(screen.getByText("-€ 42,10")).toBeInTheDocument();
    expect(api.transactions).toHaveBeenLastCalledWith(expect.objectContaining({ category_id: 1, offset: 0 }));

    fireEvent.change(screen.getByLabelText("Zoeken"), { target: { value: " super " } });
    fireEvent.change(screen.getByLabelText("Categorie"), { target: { value: "none" } });
    fireEvent.click(screen.getByLabelText("Enkel terugkerend"));
    fireEvent.click(screen.getByRole("button", { name: "Filteren" }));
    await waitFor(() =>
      expect(api.transactions).toHaveBeenLastCalledWith(
        expect.objectContaining({ q: "super", uncategorized: true, category_id: null, recurring: true }),
      ),
    );
  });

  it("wijzigt een categorie, optioneel met regel", async () => {
    search = new URLSearchParams();
    const api = makeApi();
    render(<TransactionsPage api={api} />);
    const table = await screen.findByRole("table");
    const selects = within(table).getAllByRole("combobox");
    await screen.findAllByRole("option", { name: "Hobby" });
    fireEvent.click(screen.getByLabelText(/ook een regel maken/));
    fireEvent.change(selects[1], { target: { value: "3" } });
    await waitFor(() => expect(api.setCategory).toHaveBeenCalledWith(2, 3, true));
    fireEvent.change(selects[0], { target: { value: "" } });
    await waitFor(() => expect(api.setCategory).toHaveBeenCalledWith(1, null, false));
  });
});
