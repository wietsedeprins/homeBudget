"use client";

import { useSearchParams } from "next/navigation";
import { type FormEvent, useState } from "react";

import {
  type AcceptInvitation,
  type AuthStatus,
  type InvitationInfo,
  acceptInvitation,
  fetchInvitationInfo,
} from "@/lib/api";
import { useLoad } from "@/lib/useLoad";

export type InvitationApi = {
  info: (token: string) => Promise<InvitationInfo>;
  accept: (body: AcceptInvitation) => Promise<AuthStatus>;
  /** Na aanvaarden naar het overzicht (te vervangen in tests). */
  done: () => void;
};

const DEFAULT_API: InvitationApi = {
  info: (token) => fetchInvitationInfo(token),
  accept: acceptInvitation,
  done: () => window.location.assign("/"),
};

/** Account aanmaken via een uitnodigingslink (werkt zonder aanmelden). */
export function InvitationPage({ api = DEFAULT_API }: { api?: InvitationApi }) {
  const token = useSearchParams().get("token") ?? "";
  const info = useLoad(
    () => (token ? api.info(token) : Promise.reject(new Error("Geen uitnodiging gevonden."))),
    token,
  );
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (password !== repeat) {
      setError("De wachtwoorden komen niet overeen.");
      return;
    }
    setBusy(true);
    try {
      await api.accept({ token, username: username.trim(), password });
      api.done();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Aanvaarden mislukt.");
    } finally {
      setBusy(false);
    }
  }

  if (info.loading) return <p role="status">Laden…</p>;
  if (!info.data) {
    return (
      <section className="card auth-card">
        <h1>
          Finance<span>OS</span>
        </h1>
        <p className="alert alert-error" role="alert">
          {info.error ?? "Deze uitnodiging is ongeldig of verlopen."}
        </p>
        <p className="hint">Vraag de beheerder van je gezin om een nieuwe link.</p>
      </section>
    );
  }
  return (
    <form className="card auth-card" onSubmit={(e) => void onSubmit(e)}>
      <h1>
        Finance<span>OS</span>
      </h1>
      <p className="hint">
        Je bent uitgenodigd voor het gezin <strong>{info.data.household_name}</strong> als{" "}
        {info.data.role === "admin" ? "beheerder" : "lid"}. Kies een gebruikersnaam en een
        wachtwoord van minstens 12 tekens. Dit is je FinanceOS-account, niet je KBC-login.
      </p>
      <label>
        Gebruikersnaam
        <input
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          autoComplete="username"
          required
        />
      </label>
      <label>
        Wachtwoord
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="new-password"
          minLength={12}
          required
        />
      </label>
      <label>
        Herhaal wachtwoord
        <input
          type="password"
          value={repeat}
          onChange={(e) => setRepeat(e.target.value)}
          autoComplete="new-password"
          required
        />
      </label>
      {error ? (
        <p className="alert alert-error" role="alert">
          {error}
        </p>
      ) : null}
      <button type="submit" disabled={busy}>
        Account aanmaken
      </button>
    </form>
  );
}
