import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api", () => ({
  fetchBackendState: () => Promise.resolve({ kind: "offline" }),
}));

import OverviewPage from "./page";

describe("OverviewPage", () => {
  it("toont lege kaarten zonder gefingeerde bedragen", () => {
    render(<OverviewPage />);
    expect(screen.getByRole("heading", { level: 1, name: "Overzicht" })).toBeInTheDocument();
    expect(screen.getAllByText("—")).toHaveLength(4);
    expect(screen.queryByText(/€/)).not.toBeInTheDocument();
  });
});
