"use client";

import { ACCOUNT_KIND_GROUPS, type Account, type AccountKind, type AccountScope } from "@/lib/api";

export function accountLabel(a: Account): string {
  return a.name ?? a.iban_masked;
}

/**
 * Keuze welke rekeningen meetellen: alle zichtbare, een soort, of één rekening.
 * Verborgen rekeningen staan enkel als losse keuze in de lijst.
 */
export function AccountScopeSelect({
  accounts,
  value,
  onChange,
}: {
  accounts: Account[];
  value: AccountScope;
  onChange: (scope: AccountScope) => void;
}) {
  if (accounts.length < 2) return null;
  const visible = accounts.filter((a) => !a.is_hidden);
  const kinds = (Object.keys(ACCOUNT_KIND_GROUPS) as AccountKind[]).filter((k) =>
    visible.some((a) => a.kind === k),
  );
  const hidden = accounts.length - visible.length;
  return (
    <div className="scope-select">
      <label>
        Rekeningen
        <select value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">Alle rekeningen</option>
          {kinds.length > 1 ? (
            <optgroup label="Soort">
              {kinds.map((k) => (
                <option key={k} value={`kind:${k}`}>
                  {ACCOUNT_KIND_GROUPS[k]}
                </option>
              ))}
            </optgroup>
          ) : null}
          <optgroup label="Rekening">
            {accounts.map((a) => (
              <option key={a.id} value={`account:${a.id}`}>
                {accountLabel(a)}
                {a.is_hidden ? " (verborgen)" : ""}
              </option>
            ))}
          </optgroup>
        </select>
      </label>
      {hidden > 0 && value === "" ? (
        <small className="muted">{hidden} verborgen rekening(en) tellen niet mee.</small>
      ) : null}
    </div>
  );
}
