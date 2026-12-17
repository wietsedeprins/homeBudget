"use client";

import { type FormEvent, useState } from "react";

import { Empty, ErrorAlert } from "@/components/ui";
import {
  ACCOUNT_KIND_LABELS,
  type Account,
  type AccountKind,
  fetchAccounts,
  updateAccount,
} from "@/lib/api";
import { formatAmount, formatDate, parseAmountInput } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

export type AccountsApi = {
  accounts: () => Promise<Account[]>;
  update: typeof updateAccount;
};

const DEFAULT_API: AccountsApi = {
  accounts: () => fetchAccounts(),
  update: updateAccount,
};

export function AccountsPage({ api = DEFAULT_API }: { api?: AccountsApi }) {
  const list = useLoad(api.accounts);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  async function save(
    id: number,
    changes: Parameters<typeof updateAccount>[1],
  ) {
    setError(null);
    setSaved(null);
    try {
      const updated = await api.update(id, changes);
      setSaved(`${updated.name ?? updated.iban_masked} opgeslagen.`);
      list.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Opslaan mislukt.");
    }
  }

  const accounts = list.data ?? [];
  return (
    <div className="stack">
      <p className="muted">
        Geef je rekeningen een naam en soort. Per soort of rekening kan je
        daarna filteren in Overzicht, Budgetten, Besparen en Cashflow. Een{" "}
        <strong>verborgen</strong> rekening telt niet mee in overzichten,
        budgetten, besparingen en wat Claude ziet; de verrichtingen blijven
        bewaard en staan nog bij Transacties. De{" "}
        <strong>waarschuwingsdrempel</strong> bepaalt wanneer de
        cashflowvoorspelling waarschuwt (leeg = € 0). Dit verandert niets bij de
        bank.
      </p>
      <ErrorAlert message={list.error ?? error} />
      {saved ? (
        <p className="alert alert-ok" role="status">
          {saved}
        </p>
      ) : null}
      {list.data && accounts.length === 0 ? (
        <Empty>Nog geen rekeningen: importeer eerst een KBC CSV-bestand.</Empty>
      ) : null}
      {accounts.map((a) => (
        <AccountRow
          key={`${a.id}-${a.name}-${a.kind}-${a.is_hidden}-${a.low_balance_threshold}`}
          account={a}
          onSave={save}
        />
      ))}
    </div>
  );
}

function AccountRow({
  account,
  onSave,
}: {
  account: Account;
  onSave: (
    id: number,
    changes: Parameters<typeof updateAccount>[1],
  ) => Promise<void>;
}) {
  const [name, setName] = useState(account.name ?? "");
  const [kind, setKind] = useState<AccountKind>(account.kind);
  const [hidden, setHidden] = useState(account.is_hidden);
  const [threshold, setThreshold] = useState(
    account.low_balance_threshold
      ? account.low_balance_threshold.replace(".", ",")
      : "",
  );
  const parsedThreshold = parseThreshold(threshold);
  const changed =
    name.trim() !== (account.name ?? "") ||
    kind !== account.kind ||
    hidden !== account.is_hidden ||
    parsedThreshold !== account.low_balance_threshold;

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (parsedThreshold === undefined) return;
    void onSave(account.id, {
      name: name.trim() || null,
      kind,
      is_hidden: hidden,
      low_balance_threshold: parsedThreshold,
    });
  }

  const label = account.name ?? account.iban_masked;
  return (
    <section className="card">
      <form
        className="account-form"
        aria-label={`Rekening ${label}`}
        onSubmit={onSubmit}
      >
        <div className="card-header">
          <h2>
            {label}{" "}
            {account.is_hidden ? (
              <span className="badge badge-muted">Verborgen</span>
            ) : null}
          </h2>
          <span className="muted">{account.iban_masked}</span>
        </div>
        <dl className="kv">
          <dt>Laatst geïmporteerd saldo</dt>
          <dd>
            {account.last_balance
              ? `${formatAmount(account.last_balance, account.currency)}` +
                (account.last_balance_date
                  ? ` op ${formatDate(account.last_balance_date)}`
                  : "")
              : "—"}
          </dd>
          <dt>Verrichtingen</dt>
          <dd>{account.transaction_count}</dd>
        </dl>
        <div className="form-row">
          <label>
            Naam
            <input
              value={name}
              maxLength={100}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          <label>
            Soort
            <select
              value={kind}
              onChange={(e) => setKind(e.target.value as AccountKind)}
            >
              {(Object.keys(ACCOUNT_KIND_LABELS) as AccountKind[]).map((k) => (
                <option key={k} value={k}>
                  {ACCOUNT_KIND_LABELS[k]}
                </option>
              ))}
            </select>
          </label>
          <label>
            Waarschuwen onder (€)
            <input
              className="threshold-input"
              inputMode="decimal"
              placeholder="0,00"
              value={threshold}
              aria-invalid={parsedThreshold === undefined}
              onChange={(e) => setThreshold(e.target.value)}
            />
          </label>
          <label className="inline-check">
            <input
              type="checkbox"
              checked={hidden}
              onChange={(e) => setHidden(e.target.checked)}
            />
            Verbergen in analyses
          </label>
          <button
            type="submit"
            disabled={!changed || parsedThreshold === undefined}
          >
            Opslaan
          </button>
        </div>
        {parsedThreshold === undefined ? (
          <p className="alert alert-error" role="alert">
            Ongeldige drempel: gebruik bv. 250,00 of -500,00.
          </p>
        ) : null}
      </form>
    </section>
  );
}

/** "" -> null (standaard € 0), "250,5" -> "250.50", "-500" -> "-500.00"; ongeldig -> undefined. */
export function parseThreshold(input: string): string | null | undefined {
  const text = input.trim();
  if (text === "") return null;
  const negative = text.startsWith("-");
  const parsed = parseAmountInput(negative ? text.slice(1) : text);
  if (parsed === null) return undefined;
  return negative && parsed !== "0.00" ? `-${parsed}` : parsed;
}
