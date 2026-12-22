"use client";

import { useState } from "react";

import { useIsAdmin } from "@/components/CurrentUser";
import { Empty, ErrorAlert } from "@/components/ui";
import {
  type CreatedInvitation,
  type HouseholdMember,
  type HouseholdUser,
  type Invitation,
  type Role,
  createInvitation,
  fetchHousehold,
  fetchInvitations,
  fetchUsers,
  removeUser,
  revokeInvitation,
  updateUser,
} from "@/lib/api";
import { formatDate } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

export type UsersApi = {
  users: () => Promise<HouseholdUser[]>;
  members: () => Promise<HouseholdMember[]>;
  invitations: () => Promise<Invitation[]>;
  invite: (role: Role) => Promise<CreatedInvitation>;
  revoke: (id: number) => Promise<void>;
  update: typeof updateUser;
  remove: (id: number) => Promise<void>;
};

const DEFAULT_API: UsersApi = {
  users: () => fetchUsers(),
  members: async () => (await fetchHousehold()).members,
  invitations: () => fetchInvitations(),
  invite: createInvitation,
  revoke: revokeInvitation,
  update: updateUser,
  remove: removeUser,
};

export const ROLE_LABELS: Record<Role, string> = { admin: "Beheerder", member: "Lid" };

/** Link die je doorgeeft aan wie je uitnodigt (het token wordt maar één keer getoond). */
export function invitationLink(token: string, origin: string): string {
  return `${origin}/uitnodiging?token=${encodeURIComponent(token)}`;
}

export function UsersPanel({ api = DEFAULT_API }: { api?: UsersApi }) {
  const isAdmin = useIsAdmin();
  const users = useLoad(api.users);
  const members = useLoad(api.members);
  const noInvitations = async () => [] as Invitation[];
  const invitations = useLoad(isAdmin ? api.invitations : noInvitations, String(isAdmin));
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<CreatedInvitation | null>(null);
  const [role, setRole] = useState<Role>("member");

  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      users.reload();
      invitations.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Actie mislukt.");
    }
  }

  const memberName = (id: number | null) =>
    members.data?.find((m) => m.id === id)?.name ?? "—";
  const origin = typeof window === "undefined" ? "" : window.location.origin;

  return (
    <section className="card" aria-label="Gebruikers">
      <div className="card-header">
        <h2>Gebruikers van dit gezin</h2>
      </div>
      <p className="muted">
        Elke gebruiker ziet de gedeelde rekeningen en zijn eigen privé-rekeningen. Privé-rekeningen
        van anderen verschijnen enkel als totaal in het gezinsoverzicht.
      </p>
      <ErrorAlert message={error ?? users.error} />
      {users.data && users.data.length === 0 ? <Empty>Nog geen gebruikers.</Empty> : null}
      {users.data && users.data.length > 0 ? (
        <table className="table">
          <thead>
            <tr>
              <th>Gebruiker</th>
              <th>Rol</th>
              <th>Gezinslid</th>
              <th>Laatst aangemeld</th>
              {isAdmin ? <th aria-label="Acties" /> : null}
            </tr>
          </thead>
          <tbody>
            {users.data.map((u) => (
              <tr key={u.id}>
                <td>
                  {u.username}
                  {u.is_me ? <span className="muted"> (jij)</span> : null}
                </td>
                <td>
                  {isAdmin ? (
                    <select
                      aria-label={`Rol van ${u.username}`}
                      value={u.role}
                      onChange={(e) =>
                        void run(() => api.update(u.id, { role: e.target.value as Role }))
                      }
                    >
                      <option value="admin">{ROLE_LABELS.admin}</option>
                      <option value="member">{ROLE_LABELS.member}</option>
                    </select>
                  ) : (
                    ROLE_LABELS[u.role]
                  )}
                </td>
                <td>
                  {isAdmin ? (
                    <select
                      aria-label={`Gezinslid van ${u.username}`}
                      value={u.member_id?.toString() ?? ""}
                      onChange={(e) =>
                        void run(() =>
                          api.update(
                            u.id,
                            e.target.value === ""
                              ? { unlink_member: true }
                              : { member_id: Number(e.target.value) },
                          ),
                        )
                      }
                    >
                      <option value="">Niet gekoppeld</option>
                      {(members.data ?? []).map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.name}
                        </option>
                      ))}
                    </select>
                  ) : (
                    memberName(u.member_id)
                  )}
                </td>
                <td>{u.last_login_at ? formatDate(u.last_login_at.slice(0, 10)) : "nooit"}</td>
                {isAdmin ? (
                  <td>
                    {u.is_me ? null : (
                      <button
                        type="button"
                        className="link-button"
                        onClick={() => void run(() => api.remove(u.id))}
                      >
                        Verwijderen
                      </button>
                    )}
                  </td>
                ) : null}
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}

      {isAdmin ? (
        <>
          <h3>Iemand uitnodigen</h3>
          <form
            className="form-row"
            aria-label="Uitnodiging maken"
            onSubmit={(e) => {
              e.preventDefault();
              void run(async () => setCreated(await api.invite(role)));
            }}
          >
            <label>
              Rol
              <select value={role} onChange={(e) => setRole(e.target.value as Role)}>
                <option value="member">{ROLE_LABELS.member}</option>
                <option value="admin">{ROLE_LABELS.admin}</option>
              </select>
            </label>
            <button type="submit">Uitnodigingslink maken</button>
          </form>
          {created ? (
            <div className="alert" role="status">
              <p>
                Geef deze link door (enkel nu zichtbaar, {created.valid_days} dagen geldig, één
                keer te gebruiken):
              </p>
              <code className="invite-link">{invitationLink(created.token, origin)}</code>
            </div>
          ) : null}
          {invitations.data && invitations.data.length > 0 ? (
            <ul className="plain-list" aria-label="Openstaande uitnodigingen">
              {invitations.data.map((i) => (
                <li key={i.id}>
                  {ROLE_LABELS[i.role]} – geldig tot {formatDate(i.expires_at.slice(0, 10))}{" "}
                  <button
                    type="button"
                    className="link-button"
                    onClick={() => void run(() => api.revoke(i.id))}
                  >
                    Intrekken
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </>
      ) : null}
    </section>
  );
}
