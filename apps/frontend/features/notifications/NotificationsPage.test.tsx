import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { NOTIFICATIONS_CHANGED_EVENT } from "@/lib/api";
import { notification } from "@/tests/fixtures";

import { type NotificationsApi, NotificationsPage } from "./NotificationsPage";

function makeApi() {
  return {
    list: vi.fn().mockResolvedValue({
      unread: 1,
      items: [
        notification(),
        notification({
          id: 2,
          severity: "info",
          title: "Maandrapport november 2026 is klaar",
          body: "",
          link: "/rapporten?id=7",
          read_at: "2026-12-17T10:00:00Z",
        }),
      ],
    }),
    read: vi.fn().mockResolvedValue({ updated: 1 }),
    readAll: vi.fn().mockResolvedValue({ updated: 1 }),
  } satisfies NotificationsApi;
}

describe("NotificationsPage", () => {
  it("toont meldingen met ernst, tijdstip en link", async () => {
    render(<NotificationsPage api={makeApi()} />);
    expect(await screen.findByText("1 ongelezen melding")).toBeInTheDocument();
    expect(screen.getByText("Budget Boodschappen overschreden")).toBeInTheDocument();
    expect(screen.getByText("Let op")).toHaveClass("badge-warning");
    expect(screen.getAllByText("17/12/2026 09:05")).toHaveLength(2);
    const links = screen.getAllByRole("link", { name: "Bekijken" });
    expect(links.map((l) => l.getAttribute("href"))).toEqual(["/budgetten", "/rapporten?id=7"]);
    // Enkel de ongelezen melding heeft een knop "Gelezen".
    expect(screen.getAllByRole("button", { name: "Gelezen" })).toHaveLength(1);
  });

  it("markeert als gelezen en laat de badge bijwerken", async () => {
    const api = makeApi();
    const changed = vi.fn();
    window.addEventListener(NOTIFICATIONS_CHANGED_EVENT, changed);
    render(<NotificationsPage api={api} />);
    fireEvent.click(await screen.findByRole("button", { name: "Gelezen" }));
    await waitFor(() => expect(api.read).toHaveBeenCalledWith(1));
    await waitFor(() => expect(changed).toHaveBeenCalled());
    fireEvent.click(screen.getByRole("button", { name: "Alles als gelezen markeren" }));
    await waitFor(() => expect(api.readAll).toHaveBeenCalled());
    window.removeEventListener(NOTIFICATIONS_CHANGED_EVENT, changed);
  });

  it("filtert op ongelezen", async () => {
    const api = makeApi();
    render(<NotificationsPage api={api} />);
    await screen.findByText("1 ongelezen melding");
    fireEvent.click(screen.getByLabelText("Enkel ongelezen"));
    await waitFor(() => expect(api.list).toHaveBeenLastCalledWith(true));
  });

  it("toont een lege toestand", async () => {
    const api = { ...makeApi(), list: vi.fn().mockResolvedValue({ unread: 0, items: [] }) };
    render(<NotificationsPage api={api} />);
    expect(await screen.findByText(/Geen meldingen/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Alles als gelezen markeren" })).toBeDisabled();
  });
});
