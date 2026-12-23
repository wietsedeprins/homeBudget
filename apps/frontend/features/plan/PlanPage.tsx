"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { useIsAdmin } from "@/components/CurrentUser";
import { ErrorAlert } from "@/components/ui";
import { type Billing, cancelBilling, fetchBilling, startCheckout } from "@/lib/api";
import { formatAmount, formatDate } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

export type PlanApi = {
  load: () => Promise<Billing>;
  checkout: (plan: string) => Promise<{ checkout_url: string | null }>;
  cancel: () => Promise<void>;
  /** Naar de afrekenpagina van Mollie (te vervangen in tests). */
  redirect: (url: string) => void;
};

const DEFAULT_API: PlanApi = {
  load: () => fetchBilling(),
  checkout: startCheckout,
  cancel: cancelBilling,
  redirect: (url) => window.location.assign(url),
};

const STATUS: Record<Billing["status"], string> = {
  free: "Geen abonnement nodig",
  trialing: "Proefperiode",
  active: "Actief",
  past_due: "Betaling achterstallig",
  canceled: "Opgezegd",
  expired: "Verlopen – alleen-lezen",
};

const day = (iso: string | null) => (iso ? formatDate(iso.slice(0, 10)) : "–");

export function PlanPage({ api = DEFAULT_API }: { api?: PlanApi }) {
  const billing = useLoad(() => api.load());
  const isAdmin = useIsAdmin();
  const returned = useSearchParams().get("betaling") === "klaar";
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function act(action: () => Promise<void>) {
    setError(null);
    setBusy(true);
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Er ging iets mis.");
    } finally {
      setBusy(false);
    }
  }

  if (billing.loading && !billing.data) return <p role="status">Laden…</p>;
  if (!billing.data) return <ErrorAlert message={billing.error} />;
  const b = billing.data;

  return (
    <>
      <header className="page-header">
        <h1>Plan en betaling</h1>
        <p className="muted">
          Het abonnement van je gezin voor FinanceOS zelf. Betalen gebeurt bij Mollie; FinanceOS
          ziet of bewaart geen kaart- of rekeninggegevens van je betaling.
        </p>
      </header>
      {returned ? (
        <p className="alert alert-ok" role="status">
          Bedankt! Zodra Mollie de betaling bevestigt, wordt je plan hier actief (meestal binnen
          een minuut).
        </p>
      ) : null}
      {b.read_only ? (
        <p className="alert alert-error" role="alert">
          Je abonnement is verlopen. Je gegevens blijven bewaard en je kunt ze bekijken,
          exporteren of wissen; importeren en wijzigen kan weer na het kiezen van een plan.
        </p>
      ) : null}
      <section className="card">
        <h2>Huidige situatie</h2>
        {!b.enabled ? (
          <p>Voor dit gezin zijn geen abonnementen nodig.</p>
        ) : (
          <dl className="facts">
            <dt>Status</dt>
            <dd>{STATUS[b.status]}</dd>
            <dt>Plan</dt>
            <dd>{b.plan?.name ?? "–"}</dd>
            {b.status === "trialing" ? (
              <>
                <dt>Proef tot</dt>
                <dd>{day(b.trial_ends_at)}</dd>
              </>
            ) : (
              <>
                <dt>Betaald tot</dt>
                <dd>{day(b.current_period_end)}</dd>
              </>
            )}
            <dt>Toegang tot</dt>
            <dd>{day(b.access_until)}</dd>
            <dt>Gebruik</dt>
            <dd>
              {b.users} gebruiker(s){b.plan ? ` van ${b.plan.max_users}` : ""}, {b.accounts}{" "}
              rekening(en)
              {b.plan?.max_accounts != null ? ` van ${b.plan.max_accounts}` : ""}
            </dd>
          </dl>
        )}
      </section>
      {b.enabled ? (
        <section className="card">
          <h2>Plannen</h2>
          <ul className="plan-list">
            {b.plans.map((p) => {
              const current = b.plan?.code === p.code && b.status === "active";
              return (
                <li key={p.code}>
                  <strong>{p.name}</strong> – {formatAmount(p.price_month, p.currency)} per maand
                  <br />
                  <span className="muted">
                    {p.max_users} gebruikers,{" "}
                    {p.max_accounts === null ? "onbeperkt rekeningen" : `${p.max_accounts} rekeningen`}
                  </span>
                  <br />
                  {current ? (
                    <em>Je huidige plan</em>
                  ) : isAdmin ? (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        void act(async () => {
                          const { checkout_url } = await api.checkout(p.code);
                          if (checkout_url) api.redirect(checkout_url);
                          else billing.reload();
                        })
                      }
                    >
                      Kies {p.name}
                    </button>
                  ) : null}
                </li>
              );
            })}
          </ul>
          {!isAdmin ? <p className="hint">Enkel een beheerder van het gezin kan een plan kiezen.</p> : null}
          <ErrorAlert message={error} />
          {isAdmin && (b.status === "active" || b.status === "past_due") ? (
            <button
              type="button"
              className="secondary"
              disabled={busy}
              onClick={() => {
                if (!window.confirm("Abonnement opzeggen? Je houdt toegang tot het einde van de betaalde periode.")) return;
                void act(async () => {
                  await api.cancel();
                  billing.reload();
                });
              }}
            >
              Abonnement opzeggen
            </button>
          ) : null}
        </section>
      ) : null}
    </>
  );
}
