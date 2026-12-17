import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Sidebar } from "./Sidebar";

vi.mock("next/navigation", () => ({ usePathname: () => "/transacties" }));

describe("Sidebar", () => {
  it("linkt naar alle pagina's", () => {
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
    expect(screen.getByRole("link", { name: "Systeem" })).toHaveAttribute("href", "/systeem");
    expect(screen.getByRole("link", { name: "Rapporten" })).toHaveAttribute("href", "/rapporten");
    expect(document.querySelector("[aria-disabled]")).toBeNull();
  });

  it("toont het aantal ongelezen meldingen", () => {
    const { rerender } = render(<Sidebar unread={3} />);
    expect(screen.getByRole("link", { name: /Meldingen/ })).toHaveTextContent("Meldingen3");
    expect(screen.getByLabelText("3 ongelezen")).toBeInTheDocument();
    rerender(<Sidebar unread={0} />);
    expect(screen.queryByLabelText(/ongelezen/)).not.toBeInTheDocument();
  });

  it("toont de gebruiker en een afmeldknop", () => {
    const onLogout = vi.fn();
    render(<Sidebar username="wietse" onLogout={onLogout} />);
    fireEvent.click(screen.getByRole("button", { name: "Afmelden" }));
    expect(onLogout).toHaveBeenCalled();
    expect(screen.getByText("wietse")).toBeInTheDocument();
  });
});
