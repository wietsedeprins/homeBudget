import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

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
});
