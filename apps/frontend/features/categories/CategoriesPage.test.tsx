import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { Rule } from "@/lib/api";
import { categories } from "@/tests/fixtures";

import { CategoriesPage } from "./CategoriesPage";

const rules: Rule[] = [
  { id: 1, category_id: 1, field: "counterparty", match_type: "contains", pattern: "supermarkt", amount_sign: "debit", priority: 10, is_active: true, is_system: true },
  { id: 2, category_id: 3, field: "counterparty_iban", match_type: "equals", pattern: "BE** **** **** 1234", amount_sign: "any", priority: 100, is_active: true, is_system: false },
];

function makeApi() {
  return {
    categories: vi.fn().mockResolvedValue(categories),
    rules: vi.fn().mockResolvedValue(rules),
    createCategory: vi.fn().mockResolvedValue(categories[2]),
    updateCategory: vi.fn().mockResolvedValue(categories[2]),
    deleteCategory: vi.fn().mockResolvedValue(undefined),
    createRule: vi.fn().mockResolvedValue(rules[1]),
    updateRule: vi.fn().mockResolvedValue(rules[0]),
    deleteRule: vi.fn().mockResolvedValue(undefined),
  };
}

describe("CategoriesPage", () => {
  it("toont categorieën en regels; enkel eigen items zijn verwijderbaar", async () => {
    render(<CategoriesPage api={makeApi()} />);
    expect(await screen.findByText("supermarkt", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("“BE** **** **** 1234”")).toBeInTheDocument();
    // 1 eigen categorie + 1 eigen regel
    expect(screen.getAllByRole("button", { name: "Verwijder" })).toHaveLength(2);
  });

  it("maakt categorieën en regels aan en zet regels uit", async () => {
    const api = makeApi();
    render(<CategoriesPage api={api} />);
    await screen.findByText("“supermarkt”");

    fireEvent.change(screen.getByLabelText("Naam nieuwe categorie"), { target: { value: " Huisdieren " } });
    fireEvent.submit(screen.getByRole("form", { name: "Nieuwe categorie" }));
    await waitFor(() =>
      expect(api.createCategory).toHaveBeenCalledWith({ name: "Huisdieren", kind: "expense", color: "#237a7a" }),
    );

    const ruleForm = screen.getByRole("form", { name: "Nieuwe regel" });
    fireEvent.change(screen.getByLabelText("Veld"), { target: { value: "counterparty_iban" } });
    expect(screen.queryByLabelText("Voorwaarde")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Rekeningnummer \(IBAN\)/), { target: { value: "BE68 5390 0754 7034" } });
    fireEvent.change(ruleForm.querySelector("select[required]") as HTMLSelectElement, { target: { value: "3" } });
    fireEvent.submit(ruleForm);
    await waitFor(() =>
      expect(api.createRule).toHaveBeenCalledWith(
        expect.objectContaining({ field: "counterparty_iban", match_type: "equals", category_id: 3, priority: 100 }),
      ),
    );

    fireEvent.click(screen.getByLabelText("Regel supermarkt actief"));
    await waitFor(() => expect(api.updateRule).toHaveBeenCalledWith(1, { is_active: false }));
  });
});
