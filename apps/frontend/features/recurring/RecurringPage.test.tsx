import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { categories, recurring } from "@/tests/fixtures";

import { RecurringPage } from "./RecurringPage";

describe("RecurringPage", () => {
  it("toont uitgaande en inkomende reeksen met prijswijziging en laat bevestigen/negeren", async () => {
    const api = {
      list: vi.fn().mockResolvedValue([
        recurring,
        { ...recurring, id: 10, name: "Werkgever Voorbeeld", last_amount: "2650.00", price_changed: false },
      ]),
      categories: vi.fn().mockResolvedValue(categories),
      update: vi.fn().mockResolvedValue(recurring),
    };
    render(<RecurringPage api={api} />);
    expect(await screen.findByText("Streamingdienst Voorbeeld")).toBeInTheDocument();
    expect(screen.getByText("Abonnementen en vaste uitgaven (1)")).toBeInTheDocument();
    expect(screen.getByText("Terugkerende inkomsten (1)")).toBeInTheDocument();
    expect(screen.getByText("was -€ 13,99")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Bevestig" })[0]);
    await waitFor(() => expect(api.update).toHaveBeenCalledWith(9, "confirmed"));
    fireEvent.click(screen.getByRole("button", { name: "Genegeerd" }));
    await waitFor(() => expect(api.list).toHaveBeenLastCalledWith("ignored"));
  });
});
