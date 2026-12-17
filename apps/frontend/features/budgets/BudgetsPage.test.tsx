import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { budgetStatus, categories } from "@/tests/fixtures";

import { type BudgetsApi, BudgetsPage } from "./BudgetsPage";

function makeApi() {
  return {
    latestMonth: vi.fn().mockResolvedValue("2026-12"),
    status: vi.fn().mockResolvedValue([budgetStatus]),
    budgets: vi.fn().mockResolvedValue([
      { id: 5, category_id: 1, amount: "400.00", currency: "EUR", start_month: "2026-10-01", end_month: null },
    ]),
    categories: vi.fn().mockResolvedValue(categories),
    create: vi.fn().mockResolvedValue({}),
    update: vi.fn().mockResolvedValue({}),
    remove: vi.fn().mockResolvedValue(undefined),
  } satisfies BudgetsApi;
}

describe("BudgetsPage", () => {
  it("toont de budgetstatus van de laatste maand en navigeert per maand", async () => {
    const api = makeApi();
    render(<BudgetsPage api={api} />);
    expect(await screen.findByText("Budgetten voor december 2026")).toBeInTheDocument();
    expect(await screen.findByText("Bijna op")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: /Boodschappen: 85 % gebruikt/ })).toHaveAttribute(
      "aria-valuenow",
      "85",
    );
    fireEvent.click(screen.getByRole("button", { name: "Volgende maand" }));
    await waitFor(() => expect(api.status).toHaveBeenLastCalledWith("2027-01", ""));
  });

  it("maakt een budget aan met Belgische bedragnotatie en valideert", async () => {
    const api = makeApi();
    render(<BudgetsPage api={api} />);
    await screen.findByText("Budgetten voor december 2026");
    await screen.findAllByRole("option", { name: "Hobby" });
    const form = screen.getByRole("form", { name: "Nieuw budget" });
    fireEvent.change(screen.getByLabelText("Categorie"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText(/Bedrag per maand/), { target: { value: "abc" } });
    fireEvent.submit(form);
    expect(await screen.findByRole("alert")).toHaveTextContent("groter dan nul");
    fireEvent.change(screen.getByLabelText(/Bedrag per maand/), { target: { value: "1.250,5" } });
    fireEvent.submit(form);
    await waitFor(() =>
      expect(api.create).toHaveBeenCalledWith({ category_id: 3, amount: "1250.50", start_month: "2026-12" }),
    );
    // Enkel uitgavencategorieën zijn kiesbaar.
    expect(screen.queryByRole("option", { name: "Loon & uitkeringen" })).not.toBeInTheDocument();
  });

  it("verwijdert na bevestiging", async () => {
    const api = makeApi();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<BudgetsPage api={api} />);
    await screen.findByText("Bijna op");
    await waitFor(() => expect(api.budgets).toHaveBeenCalled());
    fireEvent.click(screen.getByRole("button", { name: "Verwijder" }));
    await waitFor(() => expect(api.remove).toHaveBeenCalledWith(5));
    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining("oktober 2026"));
  });
});
