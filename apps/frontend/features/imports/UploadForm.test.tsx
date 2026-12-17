import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { ImportRecord } from "@/lib/api";

import { UploadForm } from "./UploadForm";

const base: ImportRecord = {
  id: 1,
  filename: "kbc.csv",
  status: "completed",
  period_start: "2026-11-28",
  period_end: "2026-12-02",
  rows_total: 5,
  rows_imported: 5,
  rows_duplicate: 0,
  rows_error: 0,
  errors: [],
  warnings: [],
  created_at: "2026-12-17T10:00:00Z",
};

function choose() {
  const file = new File(["x"], "kbc.csv", { type: "text/csv" });
  fireEvent.change(screen.getByLabelText("CSV-bestand"), { target: { files: [file] } });
  fireEvent.click(screen.getByRole("button", { name: "Importeren" }));
  return file;
}

describe("UploadForm", () => {
  it("is pas actief na het kiezen van een bestand", () => {
    render(<UploadForm upload={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Importeren" })).toBeDisabled();
  });

  it("toont het resultaat van een geslaagde import", async () => {
    const upload = vi.fn().mockResolvedValue({ ...base, rows_imported: 3, rows_duplicate: 2 });
    const onImported = vi.fn();
    render(<UploadForm upload={upload} onImported={onImported} />);
    const file = choose();
    expect(await screen.findByText("Import geslaagd.")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("3 nieuwe verrichting(en), 2 al aanwezig");
    expect(upload).toHaveBeenCalledWith(file);
    expect(onImported).toHaveBeenCalledOnce();
  });

  it("toont fouten per rij bij een geweigerde import", async () => {
    const upload = vi.fn().mockResolvedValue({
      ...base,
      status: "failed",
      rows_imported: 0,
      errors: [{ row: 4, column: "Datum", message: "ongeldige datum" }],
    });
    render(<UploadForm upload={upload} />);
    choose();
    expect(await screen.findByText("Import geweigerd.")).toBeInTheDocument();
    expect(screen.getByText("Rij 4 (Datum): ongeldige datum")).toBeInTheDocument();
  });

  it("toont een serverfout", async () => {
    render(<UploadForm upload={vi.fn().mockRejectedValue(new Error("Bestand groter dan 10 MB"))} />);
    choose();
    expect(await screen.findByRole("alert")).toHaveTextContent("Bestand groter dan 10 MB");
  });
});
