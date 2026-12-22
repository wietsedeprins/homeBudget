import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { CurrentUserContext } from "@/components/CurrentUser";
import type { AuthStatus, HouseholdUser } from "@/lib/api";
import { household } from "@/tests/fixtures";

import { invitationLink, type UsersApi, UsersPanel } from "./UsersPanel";

const USERS: HouseholdUser[] = [
  { id: 1, username: "an", role: "admin", member_id: 1, is_me: true, last_login_at: null },
  { id: 2, username: "bart", role: "member", member_id: null, is_me: false, last_login_at: null },
];

function makeApi(): UsersApi {
  return {
    users: vi.fn().mockResolvedValue(USERS),
    members: vi.fn().mockResolvedValue(household.members),
    invitations: vi.fn().mockResolvedValue([]),
    invite: vi.fn().mockResolvedValue({
      id: 7,
      role: "member",
      created_at: "2026-12-22T10:00:00Z",
      expires_at: "2026-12-29T10:00:00Z",
      token: "inv_fictief",
      valid_days: 7,
    }),
    revoke: vi.fn(),
    update: vi.fn().mockResolvedValue(USERS[1]),
    remove: vi.fn().mockResolvedValue(undefined),
  };
}

const MEMBER: AuthStatus = {
  setup_required: false,
  authenticated: true,
  username: "bart",
  role: "member",
  member_id: null,
};

describe("UsersPanel", () => {
  it("laat een beheerder uitnodigen en rollen wijzigen", async () => {
    const api = makeApi();
    render(<UsersPanel api={api} />);
    expect(await screen.findByText("bart")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Rol van bart"), { target: { value: "admin" } });
    await waitFor(() => expect(api.update).toHaveBeenCalledWith(2, { role: "admin" }));

    fireEvent.click(screen.getByRole("button", { name: "Uitnodigingslink maken" }));
    expect(await screen.findByText(/uitnodiging\?token=inv_fictief/)).toBeInTheDocument();
    expect(api.invite).toHaveBeenCalledWith("member");

    fireEvent.click(screen.getByRole("button", { name: "Verwijderen" }));
    await waitFor(() => expect(api.remove).toHaveBeenCalledWith(2));
  });

  it("toont een gewoon lid enkel de lijst", async () => {
    const api = makeApi();
    render(
      <CurrentUserContext.Provider value={MEMBER}>
        <UsersPanel api={api} />
      </CurrentUserContext.Provider>,
    );
    expect(await screen.findByText("bart")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Uitnodigingslink maken" })).toBeNull();
    expect(screen.queryByLabelText("Rol van bart")).toBeNull();
    expect(api.invitations).not.toHaveBeenCalled();
  });

  it("bouwt een veilige link", () => {
    expect(invitationLink("inv_a+b", "https://financeos.lan")).toBe(
      "https://financeos.lan/uitnodiging?token=inv_a%2Bb",
    );
  });
});
