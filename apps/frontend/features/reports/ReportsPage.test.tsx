import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { report } from "@/tests/fixtures";

import { type ReportsApi, ReportsPage } from "./ReportsPage";

function makeApi() {
  return {
    list: vi.fn().mockResolvedValue([
      { ...report, content: undefined },
      { ...report, id: 6, period_start: "2026-10-01", period_end: "2026-10-31", title: "Maandrapport oktober 2026" },
    ]),
    get: vi.fn().mockResolvedValue(report),
    create: vi.fn().mockResolvedValue(report),
    markdownUrl: (id: number) => `/api/backend/reports/${id}/markdown`,
  } satisfies ReportsApi;
}

describe("ReportsPage", () => {
  it("toont het meest recente rapport met exacte bedragen en bronvermelding", async () => {
    const api = makeApi();
    render(<ReportsPage api={api} />);
    const article = await screen.findByRole("article", { name: "Maandrapport november 2026" });
    expect(api.get).toHaveBeenCalledWith(7);
    const view = within(article);
    expect(view.getByText("€ 2.800,00")).toBeInTheDocument();
    expect(view.getByText("€ 1.715,61")).toBeInTheDocument();
    expect(view.getByText("(vorige maand -€ 13,99)")).toBeInTheDocument();
    expect(view.getByText(/Laatst geïmporteerde gegevens, geen live KBC-saldo/)).toBeInTheDocument();
    expect(view.getByText("€ 950,00")).toBeInTheDocument();
    expect(view.getByText("Bijna op")).toHaveClass("badge-warning");
    expect(view.getByText(/€ 13,99 → € 15,99/)).toBeInTheDocument();
    expect(view.getByRole("link", { name: "Download (Markdown)" })).toHaveAttribute(
      "href",
      "/api/backend/reports/7/markdown",
    );
  });

  it("opent het gevraagde rapport en wisselt via de lijst", async () => {
    const api = makeApi();
    render(<ReportsPage api={api} initialId={6} />);
    await waitFor(() => expect(api.get).toHaveBeenCalledWith(6));
    fireEvent.click(await screen.findByRole("button", { name: "november 2026" }));
    await waitFor(() => expect(api.get).toHaveBeenLastCalledWith(7));
  });

  it("maakt een rapport voor een gekozen maand", async () => {
    const api = makeApi();
    render(<ReportsPage api={api} />);
    await screen.findByRole("article");
    fireEvent.change(screen.getByLabelText("Maand"), { target: { value: "2026-11" } });
    fireEvent.submit(screen.getByRole("form", { name: "Rapport maken" }));
    await waitFor(() => expect(api.create).toHaveBeenCalledWith("2026-11"));
  });

  it("toont een lege toestand", async () => {
    const api = { ...makeApi(), list: vi.fn().mockResolvedValue([]) };
    render(<ReportsPage api={api} />);
    expect(await screen.findByText("Nog geen rapporten.")).toBeInTheDocument();
  });
});
