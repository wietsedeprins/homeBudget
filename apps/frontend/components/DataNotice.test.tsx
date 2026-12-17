import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { DataNotice } from "./DataNotice";

describe("DataNotice", () => {
  it("vermeldt altijd dat het geen live KBC-saldo is", () => {
    render(<DataNotice lastImport={null} />);
    expect(screen.getByText(/geen live KBC-saldo/)).toBeInTheDocument();
    expect(screen.getByRole("complementary")).toHaveTextContent("nog geen import");
  });

  it("toont de datum van de laatste import", () => {
    render(<DataNotice lastImport="15/12/2026" />);
    expect(screen.getByRole("complementary")).toHaveTextContent("Laatste import: 15/12/2026.");
  });
});
