"use client";

import { type FormEvent, useState } from "react";

import { ErrorAlert } from "@/components/ui";
import {
  type AccountInfo,
  type RecoveryCodes,
  type TotpSetup,
  changeEmail,
  changePassword,
  disableTotp,
  enableTotp,
  fetchAccount,
  renewRecoveryCodes,
  startTotpSetup,
} from "@/lib/api";
import { useLoad } from "@/lib/useLoad";

export type AccountApi = {
  load: () => Promise<AccountInfo>;
  changeEmail: (email: string, password: string) => Promise<AccountInfo>;
  changePassword: (current: string, next: string) => Promise<AccountInfo>;
  setup: (password: string) => Promise<TotpSetup>;
  enable: (code: string) => Promise<RecoveryCodes>;
  disable: (password: string, code: string) => Promise<AccountInfo>;
  renew: (password: string, code: string) => Promise<RecoveryCodes>;
};

const DEFAULT_API: AccountApi = {
  load: () => fetchAccount(),
  changeEmail,
  changePassword,
  setup: startTotpSetup,
  enable: enableTotp,
  disable: disableTotp,
  renew: renewRecoveryCodes,
};

function useAction() {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function run<T>(action: () => Promise<T>): Promise<T | null> {
    setError(null);
    setBusy(true);
    try {
      return await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Er ging iets mis.");
      return null;
    } finally {
      setBusy(false);
    }
  }
  return { error, busy, run };
}

function RecoveryList({ codes }: { codes: string[] }) {
  return (
    <div className="alert alert-warning" role="status">
      <p>
        <strong>Bewaar deze herstelcodes nu</strong> (bv. in je wachtwoordbeheerder). Elke code
        werkt één keer als je je authenticator-app kwijt bent. Ze worden niet opnieuw getoond.
      </p>
      <ul className="recovery-codes">
        {codes.map((c) => (
          <li key={c}>
            <code>{c}</code>
          </li>
        ))}
      </ul>
    </div>
  );
}

function TwoFactor({ account, api, reload }: { account: AccountInfo; api: AccountApi; reload: () => void }) {
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [setup, setSetup] = useState<TotpSetup | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const { error, busy, run } = useAction();

  async function onStart(e: FormEvent) {
    e.preventDefault();
    const result = await run(() => api.setup(password));
    if (result) {
      setSetup(result);
      setPassword("");
    }
  }
  async function onEnable(e: FormEvent) {
    e.preventDefault();
    const result = await run(() => api.enable(code.trim()));
    if (result) {
      setCodes(result.recovery_codes);
      setSetup(null);
      setCode("");
      reload();
    }
  }
  async function onDisable(e: FormEvent) {
    e.preventDefault();
    if (await run(() => api.disable(password, code.trim()))) {
      setPassword("");
      setCode("");
      setCodes(null);
      reload();
    }
  }
  async function onRenew() {
    const result = await run(() => api.renew(password, code.trim()));
    if (result) {
      setCodes(result.recovery_codes);
      setPassword("");
      setCode("");
      reload();
    }
  }

  const passwordField = (
    <label>
      Huidig wachtwoord
      <input
        type="password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        autoComplete="current-password"
        required
      />
    </label>
  );
  const codeField = (
    <label>
      Code uit je authenticator-app
      <input
        value={code}
        onChange={(e) => setCode(e.target.value)}
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="[0-9 ]{6,7}"
        required
      />
    </label>
  );

  return (
    <section className="card">
      <h2>Tweestapsverificatie</h2>
      {codes ? <RecoveryList codes={codes} /> : null}
      {account.two_factor_enabled ? (
        <>
          <p>
            <strong>Aan.</strong> Bij het aanmelden vragen we een code uit je authenticator-app.
            Nog {account.recovery_codes_left} herstelcode(s) over.
          </p>
          <form onSubmit={(e) => void onDisable(e)}>
            {passwordField}
            {codeField}
            <ErrorAlert message={error} />
            <div className="actions">
              <button type="button" disabled={busy} onClick={() => void onRenew()}>
                Nieuwe herstelcodes
              </button>
              <button type="submit" className="danger" disabled={busy}>
                Uitschakelen
              </button>
            </div>
          </form>
        </>
      ) : setup ? (
        <form onSubmit={(e) => void onEnable(e)}>
          <p>
            Voeg FinanceOS toe in een authenticator-app (bv. een wachtwoordbeheerder of
            authenticator-app op je telefoon) met deze sleutel:
          </p>
          <p>
            <code className="secret">{setup.secret.replace(/(.{4})/g, "$1 ").trim()}</code>
          </p>
          <p className="hint">
            Of open deze link op je telefoon: <a href={setup.otpauth_uri}>in authenticator-app openen</a>.
            Geef daarna de code van 6 cijfers die de app toont.
          </p>
          {codeField}
          <ErrorAlert message={error} />
          <button type="submit" disabled={busy}>
            Bevestigen en inschakelen
          </button>
        </form>
      ) : (
        <form onSubmit={(e) => void onStart(e)}>
          <p>
            Beveilig je account met een tweede stap: naast je wachtwoord een code die elke 30
            seconden verandert. Verplicht voor beheerders van een gezin op een publieke
            installatie, aangeraden voor iedereen.
          </p>
          {passwordField}
          <ErrorAlert message={error} />
          <button type="submit" disabled={busy}>
            Instellen
          </button>
        </form>
      )}
    </section>
  );
}

function EmailForm({ account, api, reload }: { account: AccountInfo; api: AccountApi; reload: () => void }) {
  const [email, setEmail] = useState(account.email ?? "");
  const [password, setPassword] = useState("");
  const [saved, setSaved] = useState(false);
  const { error, busy, run } = useAction();
  return (
    <form
      className="card"
      onSubmit={(e) => {
        e.preventDefault();
        setSaved(false);
        void run(() => api.changeEmail(email.trim(), password)).then((r) => {
          if (r) {
            setSaved(true);
            setPassword("");
            reload();
          }
        });
      }}
    >
      <h2>E-mailadres</h2>
      <p className="hint">
        {account.email
          ? account.email_verified
            ? "Bevestigd. Gebruikt voor wachtwoordherstel en meldingen over je abonnement."
            : "Nog niet bevestigd: open de link die we je stuurden."
          : "Nog geen e-mailadres: nodig om je wachtwoord te kunnen herstellen."}
      </p>
      <label>
        E-mailadres
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
      </label>
      <label>
        Huidig wachtwoord
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
          required
        />
      </label>
      <ErrorAlert message={error} />
      {saved ? (
        <p className="alert alert-ok" role="status">
          Opgeslagen. Bevestig het nieuwe adres via de link in je mailbox.
        </p>
      ) : null}
      <button type="submit" disabled={busy}>
        E-mailadres opslaan
      </button>
    </form>
  );
}

function PasswordForm({ api }: { api: AccountApi }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [saved, setSaved] = useState(false);
  const [mismatch, setMismatch] = useState(false);
  const { error, busy, run } = useAction();
  return (
    <form
      className="card"
      onSubmit={(e) => {
        e.preventDefault();
        setSaved(false);
        setMismatch(next !== repeat);
        if (next !== repeat) return;
        void run(() => api.changePassword(current, next)).then((r) => {
          if (r) {
            setSaved(true);
            setCurrent("");
            setNext("");
            setRepeat("");
          }
        });
      }}
    >
      <h2>Wachtwoord</h2>
      <p className="hint">Andere aangemelde apparaten worden afgemeld.</p>
      <label>
        Huidig wachtwoord
        <input
          type="password"
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
          autoComplete="current-password"
          required
        />
      </label>
      <label>
        Nieuw wachtwoord
        <input
          type="password"
          value={next}
          onChange={(e) => setNext(e.target.value)}
          autoComplete="new-password"
          minLength={12}
          required
        />
      </label>
      <label>
        Herhaal nieuw wachtwoord
        <input
          type="password"
          value={repeat}
          onChange={(e) => setRepeat(e.target.value)}
          autoComplete="new-password"
          required
        />
      </label>
      <ErrorAlert message={mismatch ? "De wachtwoorden komen niet overeen." : error} />
      {saved ? (
        <p className="alert alert-ok" role="status">
          Wachtwoord gewijzigd.
        </p>
      ) : null}
      <button type="submit" disabled={busy}>
        Wachtwoord wijzigen
      </button>
    </form>
  );
}

export function AccountPage({ api = DEFAULT_API }: { api?: AccountApi }) {
  const account = useLoad(() => api.load());
  if (account.loading && !account.data) return <p role="status">Laden…</p>;
  if (!account.data) return <ErrorAlert message={account.error} />;
  return (
    <>
      <header className="page-header">
        <h1>Account</h1>
        <p className="muted">
          Je FinanceOS-account <strong>{account.data.username}</strong>. Dit staat los van je
          KBC-login: FinanceOS vraagt of bewaart nooit bankcodes.
        </p>
      </header>
      <TwoFactor account={account.data} api={api} reload={account.reload} />
      <EmailForm account={account.data} api={api} reload={account.reload} />
      <PasswordForm api={api} />
    </>
  );
}
