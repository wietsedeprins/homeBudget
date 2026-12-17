import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Sidebar } from "./Sidebar";

describe("Sidebar", () => {
  it("linkt naar beschikbare pagina's en toont geplande pagina's als niet-klikbaar", () => {
    render(<Sidebar />);
    expect(screen.getByRole("link", { name: "Overzicht" })).toHaveAttribute("href", "/");
    expect(screen.queryByRole("link", { name: /Transacties/ })).not.toBeInTheDocument();
    expect(screen.getByText("Transacties").closest("[aria-disabled]")).toBeInTheDocument();
  });
});
