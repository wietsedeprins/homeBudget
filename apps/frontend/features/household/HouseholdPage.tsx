"use client";

import Link from "next/link";
import { type FormEvent, useState } from "react";

import { useIsAdmin } from "@/components/CurrentUser";
import { DataNotice } from "@/components/DataNotice";
import { Empty, ErrorAlert, MonthPicker } from "@/components/ui";
import {
  addMemberIban,
  createMember,
  deleteMember,
  fetchHousehold,
  fetchHouseholdCategories,
  fetchHouseholdOverview,
  fetchHouseholdSplit,
  type GroupSummary,
  type Household,
  type HouseholdCategories,
  type HouseholdMember,
  type HouseholdOverview,
  type MemberShare,
  removeMemberIban,
  SPLIT_MODE_LABELS,
  type SplitMode,
  type SplitReport,
  setSplitMode,
  updateMember,
} from "@/lib/api";
import { formatAmount, formatMonth, formatPercent, monthKey, parseAmountInput } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

export type HouseholdApi = {
  household: () => Promise<Household>;
  overview: (month?: string) => Promise<HouseholdOverview>;
  categories: (months: number, month?: string) => Promise<HouseholdCategories>;
  split: (months: number, month?: string) => Promise<SplitReport>;
  setMode: (mode: SplitMode) => Promise<Household>;
  create: (m: { name: string; split_percent?: string | null }) => Promise<Household>;
  update: (id: number, m: { name?: string; split_percent?: string | null }) => Promise<Household>;
  remove: (id: number) => Promise<Household>;
  addIban: (id: number, iban: string) => Promise<Household>;
  removeIban: (id: number, ibanId: number) => Promise<Household>;
};

const DEFAULT_API: HouseholdApi = {
  household: () => fetchHousehold(),
  overview: (month) => fetchHouseholdOverview(month),
  categories: (months, month) => fetchHouseholdCategories(months, month),
  split: (months, month) => fetchHouseholdSplit(months, month),
  setMode: setSplitMode,
  create: createMember,
  update: updateMember,
  remove: deleteMember,
  addIban: addMemberIban,
  removeIban: removeMemberIban,
};

const PERIODS = [3, 6, 12, 24];

export function HouseholdPage({ api = DEFAULT_API }: { api?: HouseholdApi }) {
  const isAdmin = useIsAdmin();
  const [month, setMonth] = useState("");
  const [months, setMonths] = useState(12);
  const [version, setVersion] = useState(0);
  const key = `${month}|${months}|${version}`;
  const household = useLoad(api.household, String(version));
  const overview = useLoad(() => api.overview(month || undefined), key);
  const split = useLoad(() => api.split(months, month || undefined), key);
  const categories = useLoad(() => api.categories(months, month || undefined), key);
  const [error, setError] = useState<string | null>(null);

  async function change(action: () => Promise<unknown>): Promise<boolean> {
    setError(null);
    try {
      await action();
      setVersion((v) => v + 1);
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Opslaan mislukt.");
      return false;
    }
  }

  const shownMonth = month || (overview.data?.month ? monthKey(overview.data.month) : "");
  return (
    <div className="stack">
      <DataNotice
        lastImport={
          overview.data?.month ? `gegevens t.e.m. ${formatMonth(overview.data.month)}` : null
        }
      />
      <p className="muted">
        Wie betaalt wat in het gezin? Voeg gezinsleden toe, kies bij{" "}
        <Link href="/rekeningen">Rekeningen</Link> bij wie elke rekening hoort
        en duid de gezamenlijke rekening aan met de soort &ldquo;Gezamenlijke
        rekening&rdquo;.
      </p>
      <ErrorAlert
        message={error ?? household.error ?? overview.error ?? split.error ?? categories.error}
      />
      {household.data && isAdmin ? (
        <MembersCard household={household.data} api={api} change={change} />
      ) : null}

      <div className="toolbar">
        {shownMonth ? <MonthPicker month={shownMonth} onChange={setMonth} /> : null}
        <label>
          Periode
          <select value={months} onChange={(e) => setMonths(Number(e.target.value))}>
            {PERIODS.map((p) => (
              <option key={p} value={p}>
                {p} maanden
              </option>
            ))}
          </select>
        </label>
      </div>

      {overview.data ? <OverviewSection overview={overview.data} /> : null}
      {split.data ? <SplitSection split={split.data} /> : null}
      {categories.data ? <CategoriesSection data={categories.data} /> : null}
      {overview.data?.method.length ? (
        <details className="card">
          <summary>Hoe wordt dit berekend?</summary>
          <ul>
            {[...overview.data.method].map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  );
}

// --- Gezinsleden ------------------------------------------------------------------------------
type Change = (action: () => Promise<unknown>) => Promise<boolean>;

function MembersCard({
  household,
  api,
  change,
}: {
  household: Household;
  api: HouseholdApi;
  change: Change;
}) {
  const [name, setName] = useState("");

  async function onAdd(event: FormEvent) {
    event.preventDefault();
    if (!name.trim()) return;
    if (await change(() => api.create({ name: name.trim() }))) setName("");
  }

  return (
    <section className="card">
      <div className="card-header">
        <h2>Gezinsleden</h2>
        <label>
          Verdeling gezamenlijke kosten
          <select
            value={household.split_mode}
            onChange={(e) => void change(() => api.setMode(e.target.value as SplitMode))}
          >
            {(Object.keys(SPLIT_MODE_LABELS) as SplitMode[]).map((m) => (
              <option key={m} value={m}>
                {SPLIT_MODE_LABELS[m]}
              </option>
            ))}
          </select>
        </label>
      </div>
      {household.members.length === 0 ? (
        <Empty>Nog geen gezinsleden.</Empty>
      ) : (
        household.members.map((m) => (
          <MemberRow
            key={`${m.id}-${m.name}-${m.split_percent}-${m.ibans.length}`}
            member={m}
            showPercent={household.split_mode === "fixed"}
            api={api}
            change={change}
          />
        ))
      )}
      <form className="form-row" aria-label="Gezinslid toevoegen" onSubmit={(e) => void onAdd(e)}>
        <label>
          Naam
          <input value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
        </label>
        <button type="submit" disabled={!name.trim()}>
          Toevoegen
        </button>
      </form>
    </section>
  );
}

function MemberRow({
  member,
  showPercent,
  api,
  change,
}: {
  member: HouseholdMember;
  showPercent: boolean;
  api: HouseholdApi;
  change: Change;
}) {
  const [name, setName] = useState(member.name);
  const [percent, setPercent] = useState(member.split_percent?.replace(".", ",") ?? "");
  const [iban, setIban] = useState("");
  const parsedPercent = percent.trim() === "" ? null : parseAmountInput(percent);
  const percentInvalid = percent.trim() !== "" && parsedPercent === null;
  const changed =
    name.trim() !== member.name || (showPercent && parsedPercent !== member.split_percent);

  function onSave(event: FormEvent) {
    event.preventDefault();
    if (percentInvalid) return;
    void change(() =>
      api.update(member.id, {
        name: name.trim(),
        ...(showPercent ? { split_percent: parsedPercent } : {}),
      }),
    );
  }

  async function onAddIban(event: FormEvent) {
    event.preventDefault();
    if (await change(() => api.addIban(member.id, iban))) setIban("");
  }

  function onDelete() {
    if (window.confirm(`${member.name} verwijderen? Rekeningen blijven bestaan.`)) {
      void change(() => api.remove(member.id));
    }
  }

  return (
    <div className="member-row">
      <form className="form-row" aria-label={`Gezinslid ${member.name}`} onSubmit={onSave}>
        <label>
          Naam
          <input value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
        </label>
        {showPercent ? (
          <label>
            Aandeel (%)
            <input
              className="threshold-input"
              inputMode="decimal"
              value={percent}
              aria-invalid={percentInvalid}
              onChange={(e) => setPercent(e.target.value)}
            />
          </label>
        ) : null}
        <button type="submit" disabled={!changed || percentInvalid || !name.trim()}>
          Opslaan
        </button>
        <button type="button" className="danger small" onClick={onDelete}>
          Verwijderen
        </button>
      </form>
      <span className="muted">
        {member.account_ids.length === 1
          ? "1 eigen rekening"
          : `${member.account_ids.length} eigen rekeningen`}
      </span>
      <ul className="chip-list" aria-label={`Andere rekeningnummers van ${member.name}`}>
        {member.ibans.map((i) => (
          <li key={i.id} className="badge badge-muted">
            {i.iban_masked}{" "}
            <button
              type="button"
              className="link-button"
              aria-label={`${i.iban_masked} verwijderen`}
              onClick={() => void change(() => api.removeIban(member.id, i.id))}
            >
              ×
            </button>
          </li>
        ))}
      </ul>
      <form
        className="form-row"
        aria-label={`Rekeningnummer voor ${member.name}`}
        onSubmit={(e) => void onAddIban(e)}
      >
        <label>
          Rekeningnummer bij een andere bank
          <input
            value={iban}
            placeholder="BE.. .... .... ...."
            autoComplete="off"
            onChange={(e) => setIban(e.target.value)}
          />
        </label>
        <button type="submit" className="secondary" disabled={iban.trim().length < 15}>
          Koppelen
        </button>
      </form>
    </div>
  );
}

// --- Per persoon --------------------------------------------------------------------------------
function OverviewSection({ overview }: { overview: HouseholdOverview }) {
  if (!overview.month || !overview.total) {
    return <Empty>Nog geen gegevens: importeer eerst een KBC CSV-bestand.</Empty>;
  }
  const cur = overview.currency;
  return (
    <section className="card">
      <h2>Per persoon – {formatMonth(overview.month)}</h2>
      <div className="household-groups">
        {[...overview.groups, overview.total].map((g) => (
          <GroupCard key={g.key} group={g} currency={cur} />
        ))}
      </div>
    </section>
  );
}

function GroupCard({ group, currency }: { group: GroupSummary; currency: string }) {
  return (
    <article className="card" aria-label={group.label}>
      <h3>{group.label}</h3>
      <p className="muted">
        {group.account_count === 1 ? "1 rekening" : `${group.account_count} rekeningen`}
      </p>
      <dl className="kv">
        <dt>Inkomsten</dt>
        <dd>{formatAmount(group.income, currency)}</dd>
        <dt>Uitgaven</dt>
        <dd>{formatAmount(group.expenses, currency)}</dd>
        <dt>Saldo</dt>
        <dd className={group.net.startsWith("-") ? "negative" : undefined}>
          {formatAmount(group.net, currency)}
        </dd>
      </dl>
      {group.top_categories.length > 0 ? (
        <ul className="muted">
          {group.top_categories.map((c) => (
            <li key={c.name}>
              <span>{c.name}</span>
              <span>{formatAmount(c.amount, currency)}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </article>
  );
}

// --- Verdeling gezamenlijke kosten ------------------------------------------------------------
function SplitSection({ split }: { split: SplitReport }) {
  const cur = split.currency;
  return (
    <section className="card">
      <h2>Verdeling gezamenlijke kosten</h2>
      <p className="muted">
        {split.mode_label}
        {split.months.length > 0
          ? ` · ${split.months.length} maanden · gezamenlijke kosten ` +
            formatAmount(split.joint_expenses, cur)
          : ""}
      </p>
      {split.notes.length > 0 ? (
        <ul className="alert alert-warning" aria-label="Opmerkingen">
          {split.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      ) : null}
      {split.totals.length > 0 ? (
        <>
          <ShareTable label="Verdeling over de periode" shares={split.totals} currency={cur} />
          <div className="table-scroll">
            <table className="table" aria-label="Verdeling per maand">
              <thead>
                <tr>
                  <th>Maand</th>
                  <th className="num">Kosten</th>
                  {split.totals.map((s) => (
                    <th key={s.member_id} className="num">
                      {s.name}
                    </th>
                  ))}
                  <th className="num">Andere stortingen</th>
                </tr>
              </thead>
              <tbody>
                {split.months.map((m) => (
                  <tr key={m.month}>
                    <td>{formatMonth(m.month)}</td>
                    <td className="num">{formatAmount(m.joint_expenses, cur)}</td>
                    {m.members.map((s) => (
                      <td key={s.member_id} className="num">
                        <Difference value={s.difference} currency={cur} />
                      </td>
                    ))}
                    <td className="num">{formatAmount(m.other_deposits, cur)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted">
            Per maand: verschil tussen bijdrage en verwacht aandeel (+ = meer
            bijgedragen). &ldquo;Andere stortingen&rdquo; komen niet van een
            gekende rekening van een gezinslid.
          </p>
        </>
      ) : null}
    </section>
  );
}

function ShareTable({
  label,
  shares,
  currency,
}: {
  label: string;
  shares: MemberShare[];
  currency: string;
}) {
  return (
    <table className="table" aria-label={label}>
      <thead>
        <tr>
          <th>Gezinslid</th>
          <th className="num">Aandeel</th>
          <th className="num">Bijgedragen</th>
          <th className="num">Verwacht</th>
          <th className="num">Verschil</th>
        </tr>
      </thead>
      <tbody>
        {shares.map((s) => (
          <tr key={s.member_id}>
            <td>{s.name}</td>
            <td className="num">{formatPercent(s.share_percent)}</td>
            <td className="num">{formatAmount(s.contributed, currency)}</td>
            <td className="num">{formatAmount(s.expected, currency)}</td>
            <td className="num">
              <Difference value={s.difference} currency={currency} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Difference({ value, currency }: { value: string; currency: string }) {
  const negative = value.startsWith("-");
  const zero = /^-?0(\.0+)?$/.test(value);
  return (
    <span className={zero ? undefined : negative ? "negative" : "positive"}>
      {!negative && !zero ? "+" : ""}
      {formatAmount(value, currency)}
    </span>
  );
}

// --- Gezinskosten per categorie -------------------------------------------------------------------
function CategoriesSection({ data }: { data: HouseholdCategories }) {
  if (data.categories.length === 0) return null;
  const cur = data.currency;
  return (
    <section className="card">
      <h2>Gezinskosten per categorie</h2>
      <p className="muted">
        {formatMonth(data.months[0])} – {formatMonth(data.months[data.months.length - 1])} ·
        totaal {formatAmount(data.total, cur)}
      </p>
      <div className="table-scroll">
        <table className="table" aria-label="Gezinskosten per categorie">
          <thead>
            <tr>
              <th>Categorie</th>
              {data.groups.map((g) => (
                <th key={g.key} className="num">
                  {g.label}
                </th>
              ))}
              <th className="num">Totaal</th>
              <th className="num">Gem. per maand</th>
            </tr>
          </thead>
          <tbody>
            {data.categories.map((c) => (
              <tr key={c.name}>
                <td>{c.name}</td>
                {data.groups.map((g) => (
                  <td key={g.key} className="num">
                    {c.by_group[g.key] ? formatAmount(c.by_group[g.key], cur) : "—"}
                  </td>
                ))}
                <td className="num">{formatAmount(c.total, cur)}</td>
                <td className="num">{formatAmount(c.average, cur)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
