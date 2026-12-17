import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { accounts, goal } from "@/tests/fixtures";

import { draftToInput, SavingsPage } from "./SavingsPage";

describe("draftToInput", () => {
  it("valideert en zet om", () => {
    expect(draftToInput({ name: "", target: "100", date: "", source: "", manual: "" })).toMatch(/naam/);
    expect(draftToInput({ name: "A", target: "0", date: "", source: "", manual: "" })).toMatch(/groter/);
    expect(
      draftToInput({ name: " Reis ", target: "2.500", date: "2027-06-30", source: "manual", manual: "120,5" }),
    ).toEqual({
      name: "Reis",
      target_amount: "2500.00",
      target_date: "2027-06-30",
      account_id: null,
      manual_amount: "120.50",
    });
    expect(draftToInput({ name: "B", target: "10", date: "", source: "1", manual: "" })).toMatchObject({
      account_id: 1,
      manual_amount: null,
    });
  });
});

describe("SavingsPage", () => {
  it("toont voortgang en benodigd bedrag per maand en maakt een doel aan", async () => {
    const api = {
      goals: vi.fn().mockResolvedValue([goal]),
      accounts: vi.fn().mockResolvedValue(accounts),
      create: vi.fn().mockResolvedValue(goal),
      update: vi.fn().mockResolvedValue(goal),
      remove: vi.fn().mockResolvedValue(undefined),
    };
    render(<SavingsPage api={api} />);
    expect(await screen.findByText("Buffer")).toBeInTheDocument();
    expect(screen.getByText(/nog € 571,43 per maand/)).toBeInTheDocument();
    expect(screen.getByText(/Laatst geïmporteerd saldo/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Naam"), { target: { value: "Reis" } });
    fireEvent.change(screen.getByLabelText(/Doelbedrag/), { target: { value: "2500" } });
    fireEvent.click(screen.getByRole("button", { name: "Toevoegen" }));
    await waitFor(() =>
      expect(api.create).toHaveBeenCalledWith(
        expect.objectContaining({ name: "Reis", target_amount: "2500.00", account_id: null }),
      ),
    );

    fireEvent.click(screen.getByRole("button", { name: "Wijzig" }));
    expect(screen.getByLabelText("Naam")).toHaveValue("Buffer");
    fireEvent.click(screen.getByRole("button", { name: "Bewaren" }));
    await waitFor(() => expect(api.update).toHaveBeenCalledWith(3, expect.objectContaining({ account_id: 1 })));
  });
});
