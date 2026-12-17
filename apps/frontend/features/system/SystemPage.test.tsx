import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { JobRun } from "@/lib/api";
import { systemStatus } from "@/tests/fixtures";

import { type SystemApi, SystemPage } from "./SystemPage";

const run = (overrides: Partial<JobRun>): JobRun => ({
  id: 9,
  job: "backup",
  label: "Back-up",
  status: "ok",
  message: "financeos-20261217-100000.fosbak gemaakt",
  started_at: "2026-12-17T10:00:00Z",
  finished_at: "2026-12-17T10:00:02Z",
  ...overrides,
});

function makeApi(status = systemStatus()) {
  return {
    status: vi.fn().mockResolvedValue(status),
    scan: vi.fn().mockResolvedValue(run({ job: "import_scan", label: "Importdetectie", message: "1 nieuw bestand(en) ingelezen, 0 mislukt, 0 al gekend" })),
    backup: vi.fn().mockResolvedValue(run({})),
    restoreTest: vi.fn().mockResolvedValue(run({ job: "restore_test", label: "Hersteltest", status: "failed", message: "Hersteltest: aantal rijen wijkt af (transactions)." })),
  } satisfies SystemApi;
}

describe("SystemPage", () => {
  it("toont importdetectie en back-ups", async () => {
    render(<SystemPage api={makeApi()} />);
    expect(await screen.findByText("Aan: elke 5 minuten")).toBeInTheDocument();
    expect(screen.getByText(/1 al gekend/)).toBeInTheDocument();
    expect(screen.getByText("financeos-20261217-020000.fosbak")).toBeInTheDocument();
    expect(screen.getByText("1,5 kB")).toBeInTheDocument();
    expect(screen.getByText("Nog niet getest")).toBeInTheDocument();
    expect(screen.getByText(/app.cli restore/)).toBeInTheDocument();
  });

  it("voert taken uit en toont het resultaat", async () => {
    const api = makeApi();
    render(<SystemPage api={api} />);
    fireEvent.click(await screen.findByRole("button", { name: "Nu scannen" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Importdetectie: 1 nieuw");
    fireEvent.click(screen.getByRole("button", { name: "Nu back-up maken" }));
    await waitFor(() => expect(api.backup).toHaveBeenCalled());
    fireEvent.click(screen.getByRole("button", { name: "Hersteltest uitvoeren" }));
    const alert = await screen.findByText(/aantal rijen wijkt af/);
    expect(alert).toHaveClass("alert-error");
    expect(api.status).toHaveBeenCalledTimes(4);
  });

  it("legt uit hoe back-ups in te stellen", async () => {
    const base = systemStatus();
    const api = makeApi(
      systemStatus({
        scheduler_enabled: false,
        backups: { ...base.backups, configured: false, files: [], last_backup: null },
      }),
    );
    render(<SystemPage api={api} />);
    expect(await screen.findByText(/Back-ups zijn niet ingesteld/)).toBeInTheDocument();
    expect(screen.getByText(/Geplande taken staan uit/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Nu back-up maken" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Hersteltest uitvoeren" })).toBeDisabled();
  });
});
