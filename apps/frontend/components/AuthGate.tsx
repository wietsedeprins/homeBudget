"use client";

import {
  type FormEvent,
  type ReactNode,
  useCallback,
  useEffect,
  useState,
} from "react";

import { usePathname } from "next/navigation";

import { CurrentUserContext } from "@/components/CurrentUser";
import { Sidebar } from "@/components/Sidebar";
import {
  type AuthStatus,
  type Credentials,
  fetchAuthStatus,
  fetchUnreadCount,
  login as apiLogin,
  NOTIFICATIONS_CHANGED_EVENT,
  logout as apiLogout,
  setupUser,
  UNAUTHORIZED_EVENT,
} from "@/lib/api";

type Api = {
  status: () => Promise<AuthStatus>;
  login: (c: Credentials) => Promise<AuthStatus>;
  setup: (c: Credentials) => Promise<AuthStatus>;
  logout: () => Promise<void>;
  /** Aantal ongelezen meldingen (badge in de navigatie); optioneel. */
  unread?: () => Promise<number>;
};

const UNREAD_POLL_MS = 60_000;

const DEFAULT_API: Api = {
  status: () => fetchAuthStatus(),
  login: apiLogin,
  setup: setupUser,
  logout: apiLogout,
  unread: async () => (await fetchUnreadCount()).unread,
};

/** Toont de app enkel na aanmelden; bij de eerste start wordt een gebruiker aangemaakt. */
/** Pagina's die zonder aanmelden werken (uitnodiging aanvaarden). */
const PUBLIC_PATHS = ["/uitnodiging"];

export function AuthGate({
  children,
  api = DEFAULT_API,
}: {
  children: ReactNode;
  api?: Api;
}) {
  const pathname = usePathname();
  if (PUBLIC_PATHS.some((p) => pathname?.startsWith(p))) {
    return <main className="auth-screen">{children}</main>;
  }
  return <Gate api={api}>{children}</Gate>;
}

function Gate({ children, api }: { children: ReactNode; api: Api }) {
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [offline, setOffline] = useState(false);

  const refresh = useCallback(() => {
    api
      .status()
      .then((s) => {
        setStatus(s);
        setOffline(false);
      })
      .catch(() => setOffline(true));
  }, [api]);

  useEffect(() => {
    refresh();
    window.addEventListener(UNAUTHORIZED_EVENT, refresh);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, refresh);
  }, [refresh]);

  const [unread, setUnread] = useState(0);
  const authenticated = status?.authenticated === true;
  useEffect(() => {
    const load = api.unread;
    if (!authenticated || !load) return;
    let active = true;
    const update = () => {
      load()
        .then((n) => {
          if (active) setUnread(n);
        })
        .catch(() => undefined);
    };
    update();
    const timer = window.setInterval(update, UNREAD_POLL_MS);
    window.addEventListener(NOTIFICATIONS_CHANGED_EVENT, update);
    return () => {
      active = false;
      window.clearInterval(timer);
      window.removeEventListener(NOTIFICATIONS_CHANGED_EVENT, update);
    };
  }, [api, authenticated]);

  if (offline) {
    return (
      <main className="auth-screen">
        <section className="card auth-card">
          <h1>FinanceOS</h1>
          <p role="alert">
            De backend is niet bereikbaar. Controleer of Docker draait.
          </p>
          <button type="button" onClick={refresh}>
            Opnieuw proberen
          </button>
        </section>
      </main>
    );
  }
  if (status === null) {
    return (
      <main className="auth-screen">
        <p role="status">Laden…</p>
      </main>
    );
  }
  if (!status.authenticated) {
    return (
      <LoginForm
        setup={status.setup_required}
        submit={status.setup_required ? api.setup : api.login}
        onDone={setStatus}
      />
    );
  }
  return (
    <CurrentUserContext.Provider value={status}>
      <div className="shell">
        <Sidebar
          username={status.username}
          householdName={status.household_name ?? null}
          unread={unread}
          onLogout={() => {
            api.logout().finally(refresh);
          }}
        />
        <main className="content">{children}</main>
      </div>
    </CurrentUserContext.Provider>
  );
}

function LoginForm({
  setup,
  submit,
  onDone,
}: {
  setup: boolean;
  submit: (c: Credentials) => Promise<AuthStatus>;
  onDone: (s: AuthStatus) => void;
}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (setup && password !== repeat) {
      setError("De wachtwoorden komen niet overeen.");
      return;
    }
    setBusy(true);
    try {
      onDone(await submit({ username: username.trim(), password }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Aanmelden mislukt.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-screen">
      <form className="card auth-card" onSubmit={onSubmit}>
        <h1>
          Finance<span>OS</span>
        </h1>
        <p className="hint">
          {setup
            ? "Eerste start: kies een gebruikersnaam en een wachtwoord van minstens 12 tekens. Dit is je lokale FinanceOS-account, niet je KBC-login."
            : "Meld je aan met je lokale FinanceOS-account."}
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
            autoComplete={setup ? "new-password" : "current-password"}
            minLength={setup ? 12 : undefined}
            required
          />
        </label>
        {setup ? (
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
        ) : null}
        {error ? (
          <p className="alert alert-error" role="alert">
            {error}
          </p>
        ) : null}
        <button type="submit" disabled={busy}>
          {setup ? "Account aanmaken" : "Aanmelden"}
        </button>
      </form>
    </main>
  );
}
