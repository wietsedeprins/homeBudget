import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { LegalPage } from "./LegalPage";

const info = {
  public: true,
  registration_open: true,
  billing: true,
  trial_days: 30,
  operator_name: "Fictieve Uitbater",
  contact_email: "info@example.test",
  plans: [],
};

describe("LegalPage", () => {
  it("is duidelijk gemarkeerd als sjabloon en vult de uitbater in", async () => {
    render(<LegalPage kind="privacy" load={vi.fn().mockResolvedValue(info)} />);
    expect(screen.getByRole("note")).toHaveTextContent("Sjabloon");
    expect(await screen.findByText(/Fictieve Uitbater/)).toBeInTheDocument();
    expect(screen.getByText(/nooit je bankcodes/)).toBeInTheDocument();
  });
});
