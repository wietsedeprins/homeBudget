import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Sidebar } from "./Sidebar";

vi.mock("next/navigation", () => ({ usePathname: () => "/transacties" }));

describe("Sidebar", () => {
  it("linkt naar beschikbare pagina's en toont geplande pagina's als niet-klikbaar", () => {
    render(<Sidebar />);
    expect(screen.getByRole("link", { name: "Overzicht" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Transacties" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("link", { name: "Categorieën" })).toHaveAttribute(
      "href",
      "/categorieen",
    );
    expect(screen.queryByRole("link", { name: /Instellingen/ })).not.toBeInTheDocument();
    expect(screen.getByText("Instellingen").closest("[aria-disabled]")).toBeInTheDocument();
  });

  it("toont de gebruiker en een afmeldknop", () => {
    const onLogout = vi.fn();
    render(<Sidebar username="wietse" onLogout={onLogout} />);
    fireEvent.click(screen.getByRole("button", { name: "Afmelden" }));
    expect(onLogout).toHaveBeenCalled();
    expect(screen.getByText("wietse")).toBeInTheDocument();
  });
});
