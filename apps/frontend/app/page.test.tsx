import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api", () => ({
  fetchBackendState: () => Promise.resolve({ kind: "offline" }),
  fetchAccounts: () => Promise.resolve([]),
  fetchImports: () => Promise.resolve([]),
  fetchMonthlySummary: () => Promise.reject(new Error("geen data")),
}));

import OverviewPage from "./page";

describe("OverviewPage", () => {
  it("toont lege kaarten zonder gefingeerde bedragen", async () => {
    render(<OverviewPage />);
    expect(screen.getByRole("heading", { level: 1, name: "Overzicht" })).toBeInTheDocument();
    expect(await screen.findByText(/Draait de backend/)).toBeInTheDocument();
    expect(screen.getByText(/nog geen import/)).toBeInTheDocument();
    expect(screen.getAllByText("—")).toHaveLength(4);
    expect(screen.queryByText(/€/)).not.toBeInTheDocument();
  });
});
