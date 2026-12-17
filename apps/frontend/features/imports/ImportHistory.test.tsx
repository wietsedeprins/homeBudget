import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ImportHistory } from "./ImportHistory";

describe("ImportHistory", () => {
  it("toont imports met periode en status", async () => {
    const load = () =>
      Promise.resolve([
        {
          id: 2,
          filename: "kbc-dec.csv",
          status: "completed" as const,
          period_start: "2026-12-01",
          period_end: "2026-12-15",
          rows_total: 10,
          rows_imported: 8,
          rows_duplicate: 2,
          rows_error: 0,
          errors: [],
          warnings: [],
          created_at: "2026-12-16T09:00:00Z",
        },
      ]);
    render(<ImportHistory load={load} />);
    expect(await screen.findByText("kbc-dec.csv")).toBeInTheDocument();
    expect(screen.getByText("01/12/2026 – 15/12/2026")).toBeInTheDocument();
    expect(screen.getByText("Geslaagd")).toBeInTheDocument();
  });

  it("meldt een lege geschiedenis", async () => {
    render(<ImportHistory load={() => Promise.resolve([])} />);
    expect(await screen.findByText("Nog geen imports.")).toBeInTheDocument();
  });

  it("maakt een import ongedaan na bevestiging", async () => {
    const record = {
      id: 7,
      filename: "kbc-nov.csv",
      status: "completed" as const,
      period_start: "2026-11-01",
      period_end: "2026-11-30",
      rows_total: 5,
      rows_imported: 5,
      rows_duplicate: 0,
      rows_error: 0,
      errors: [],
      warnings: [],
      created_at: "2026-12-01T09:00:00Z",
    };
    const load = vi.fn().mockResolvedValueOnce([record]).mockResolvedValue([]);
    const undo = vi.fn().mockResolvedValue({ transactions: 5, accounts: 1, imports: 1 });
    const confirm = vi.fn().mockReturnValueOnce(false).mockReturnValue(true);
    render(<ImportHistory load={load} undo={undo} confirm={confirm} />);
    const button = await screen.findByRole("button", { name: "Ongedaan maken: kbc-nov.csv" });
    fireEvent.click(button);
    expect(undo).not.toHaveBeenCalled();
    fireEvent.click(button);
    expect(await screen.findByRole("status")).toHaveTextContent(
      "5 verrichtingen verwijderd, 1 lege rekening(en) verwijderd.",
    );
    expect(undo).toHaveBeenCalledWith(7);
    expect(confirm.mock.calls[0][0]).toContain("niet bij de bank");
    await waitFor(() => expect(screen.getByText("Nog geen imports.")).toBeInTheDocument());
  });
});
