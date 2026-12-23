"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";

import {
  type Message,
  type PublicInfo,
  type Registration,
  fetchPublicInfo,
  forgotPassword,
  register,
  resendVerification,
  resetPassword,
  verifyEmail,
} from "@/lib/api";
import { formatAmount } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

/** Publieke pagina's (Sprint 12): werken zonder aanmelden. */
export type PublicApi = {
  info: () => Promise<PublicInfo>;
  register: (body: Registration) => Promise<Message>;
  verify: (token: string) => Promise<Message>;
  resend: (email: string) => Promise<Message>;
  forgot: (email: string) => Promise<Message>;
  reset: (token: string, password: string) => Promise<Message>;
};

const DEFAULT_API: PublicApi = {
  info: () => fetchPublicInfo(),
  register,
  verify: verifyEmail,
  resend: resendVerification,
  forgot: forgotPassword,
  reset: resetPassword,
};

function Card({ children }: { children: ReactNode }) {
  return (
    <section className="card auth-card">
      <h1>
        Finance<span>OS</span>
      </h1>
      {children}
    </section>
  );
}

function useSubmit() {
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function run(action: () => Promise<Message>) {
    setError(null);
    setBusy(true);
    try {
      setDone((await action()).message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Er ging iets mis.");
    } finally {
      setBusy(false);
    }
  }
  return { error, setError, done, busy, run };
}

function Feedback({ error, done }: { error: string | null; done: string | null }) {
  return (
    <>
      {error ? (
        <p className="alert alert-error" role="alert">
          {error}
        </p>
      ) : null}
      {done ? (
        <p className="alert alert-ok" role="status">
          {done}
        </p>
      ) : null}
    </>
  );
}

const BACK = (
  <p className="hint">
    <Link href="/">Terug naar aanmelden</Link>
  </p>
);

export function RegisterPage({ api = DEFAULT_API }: { api?: PublicApi }) {
  const info = useLoad(() => api.info());
  const [form, setForm] = useState({
    household_name: "",
    username: "",
    email: "",
    password: "",
    repeat: "",
    accept_terms: false,
  });
  const { error, setError, done, busy, run } = useSubmit();
  const set = (key: keyof typeof form) => (e: { target: HTMLInputElement }) =>
    setForm((f) => ({
      ...f,
      [key]: e.target.type === "checkbox" ? e.target.checked : e.target.value,
    }));

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (form.password !== form.repeat) {
      setError("De wachtwoorden komen niet overeen.");
      return;
    }
    void run(() =>
      api.register({
        household_name: form.household_name.trim(),
        username: form.username.trim(),
        email: form.email.trim(),
        password: form.password,
        accept_terms: form.accept_terms,
      }),
    );
  }

  if (info.loading) return <p role="status">Laden…</p>;
  if (!info.data?.registration_open) {
    return (
      <Card>
        <p className="alert alert-error" role="alert">
          Registreren is op deze installatie niet mogelijk. Vraag de beheerder van je gezin
          om een uitnodiging.
        </p>
        {BACK}
      </Card>
    );
  }
  if (done) {
    return (
      <Card>
        <Feedback error={null} done={done} />
        <p className="hint">Geen e-mail gekregen? Kijk ook in je spam-map.</p>
        {BACK}
      </Card>
    );
  }
  const plans = info.data.plans;
  return (
    <form className="card auth-card" onSubmit={onSubmit}>
      <h1>
        Finance<span>OS</span>
      </h1>
      <p className="hint">
        Maak een gezin aan; jij wordt beheerder en kunt daarna gezinsleden uitnodigen.
        {info.data.billing
          ? ` Je begint met een gratis proefperiode van ${info.data.trial_days} dagen.`
          : null}{" "}
        FinanceOS vraagt nooit je bankcodes: je importeert zelf CSV-exports.
      </p>
      {plans.length ? (
        <ul className="hint">
          {plans.map((p) => (
            <li key={p.code}>
              {p.name}: {formatAmount(p.price_month, p.currency)} per maand – {p.max_users}{" "}
              gebruikers,{" "}
              {p.max_accounts === null ? "onbeperkt rekeningen" : `${p.max_accounts} rekeningen`}
            </li>
          ))}
        </ul>
      ) : null}
      <label>
        Naam van het gezin
        <input value={form.household_name} onChange={set("household_name")} required maxLength={80} />
      </label>
      <label>
        Gebruikersnaam
        <input value={form.username} onChange={set("username")} autoComplete="username" required />
      </label>
      <label>
        E-mailadres
        <input type="email" value={form.email} onChange={set("email")} autoComplete="email" required />
      </label>
      <label>
        Wachtwoord
        <input
          type="password"
          value={form.password}
          onChange={set("password")}
          autoComplete="new-password"
          minLength={12}
          required
        />
      </label>
      <label>
        Herhaal wachtwoord
        <input
          type="password"
          value={form.repeat}
          onChange={set("repeat")}
          autoComplete="new-password"
          required
        />
      </label>
      <label className="checkbox">
        <input type="checkbox" checked={form.accept_terms} onChange={set("accept_terms")} required />
        <span>
          Ik aanvaard de <Link href="/voorwaarden">voorwaarden</Link> en de{" "}
          <Link href="/privacy">privacyverklaring</Link>.
        </span>
      </label>
      <Feedback error={error} done={null} />
      <button type="submit" disabled={busy}>
        Gezin aanmaken
      </button>
      {BACK}
    </form>
  );
}

export function VerifyEmailPage({ api = DEFAULT_API }: { api?: PublicApi }) {
  const token = useSearchParams().get("token") ?? "";
  const { error, done, busy, run } = useSubmit();
  const [email, setEmail] = useState("");
  const resend = useSubmit();
  const started = useRef<string | null>(null);

  useEffect(() => {
    // Eenmalig per token (de link werkt maar één keer, ook in React StrictMode).
    if (!token || started.current === token) return;
    started.current = token;
    void run(() => api.verify(token));
  }, [token, api, run]);

  return (
    <Card>
      {!token ? <p className="hint">Open de link uit je e-mail.</p> : null}
      {busy ? <p role="status">Bezig met bevestigen…</p> : null}
      <Feedback error={error} done={done} />
      {error || !token ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void resend.run(() => api.resend(email.trim()));
          }}
        >
          <label>
            E-mailadres
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </label>
          <Feedback error={resend.error} done={resend.done} />
          <button type="submit" disabled={resend.busy}>
            Nieuwe link sturen
          </button>
        </form>
      ) : null}
      {BACK}
    </Card>
  );
}

export function ForgotPasswordPage({ api = DEFAULT_API }: { api?: PublicApi }) {
  const [email, setEmail] = useState("");
  const { error, done, busy, run } = useSubmit();
  return (
    <form
      className="card auth-card"
      onSubmit={(e) => {
        e.preventDefault();
        void run(() => api.forgot(email.trim()));
      }}
    >
      <h1>
        Finance<span>OS</span>
      </h1>
      <p className="hint">
        Geef het e-mailadres van je FinanceOS-account. Je krijgt een link om een nieuw
        wachtwoord te kiezen (1 uur geldig).
      </p>
      <label>
        E-mailadres
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
      </label>
      <Feedback error={error} done={done} />
      <button type="submit" disabled={busy || done !== null}>
        Link sturen
      </button>
      {BACK}
    </form>
  );
}

export function ResetPasswordPage({ api = DEFAULT_API }: { api?: PublicApi }) {
  const token = useSearchParams().get("token") ?? "";
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const { error, setError, done, busy, run } = useSubmit();
  return (
    <form
      className="card auth-card"
      onSubmit={(e) => {
        e.preventDefault();
        if (password !== repeat) {
          setError("De wachtwoorden komen niet overeen.");
          return;
        }
        void run(() => api.reset(token, password));
      }}
    >
      <h1>
        Finance<span>OS</span>
      </h1>
      <p className="hint">Kies een nieuw wachtwoord van minstens 12 tekens.</p>
      <label>
        Nieuw wachtwoord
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
      <Feedback error={error} done={done} />
      <button type="submit" disabled={busy || done !== null || !token}>
        Wachtwoord opslaan
      </button>
      {BACK}
    </form>
  );
}
