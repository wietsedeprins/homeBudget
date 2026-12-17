"use client";

import { type FormEvent, useState } from "react";

import { Empty, ErrorAlert, ProgressBar } from "@/components/ui";
import {
  type Account,
  createSavingsGoal,
  deleteSavingsGoal,
  fetchAccounts,
  fetchSavingsGoals,
  type SavingsGoal,
  type SavingsGoalInput,
  updateSavingsGoal,
} from "@/lib/api";
import { formatAmount, formatDate, formatPercent, parseAmountInput } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

export type SavingsApi = {
  goals: () => Promise<SavingsGoal[]>;
  accounts: () => Promise<Account[]>;
  create: (g: SavingsGoalInput) => Promise<SavingsGoal>;
  update: (id: number, g: Partial<SavingsGoalInput>) => Promise<SavingsGoal>;
  remove: (id: number) => Promise<void>;
};

const DEFAULT_API: SavingsApi = {
  goals: () => fetchSavingsGoals(),
  accounts: () => fetchAccounts(),
  create: createSavingsGoal,
  update: updateSavingsGoal,
  remove: deleteSavingsGoal,
};

type Draft = { name: string; target: string; date: string; source: string; manual: string };
const EMPTY_DRAFT: Draft = { name: "", target: "", date: "", source: "", manual: "" };

function draftFrom(g: SavingsGoal): Draft {
  return {
    name: g.name,
    target: g.target_amount.replace(".", ","),
    date: g.target_date ?? "",
    source: g.account_id ? String(g.account_id) : g.source === "manual" ? "manual" : "",
    manual: g.source === "manual" ? g.current_amount.replace(".", ",") : "",
  };
}

/** Zet het formulier om naar API-invoer, of geeft een foutmelding terug. */
export function draftToInput(d: Draft): SavingsGoalInput | string {
  const target = parseAmountInput(d.target);
  if (!d.name.trim()) return "Geef het spaardoel een naam.";
  if (!target || target === "0.00") return "Het doelbedrag moet groter dan nul zijn.";
  let manual: string | null = null;
  if (d.source === "manual") {
    manual = parseAmountInput(d.manual || "0");
    if (manual === null) return "Ongeldig huidig bedrag.";
  }
  return {
    name: d.name.trim(),
    target_amount: target,
    target_date: d.date || null,
    account_id: d.source && d.source !== "manual" ? Number.parseInt(d.source, 10) : null,
    manual_amount: manual,
  };
}

const SOURCE_TEXT: Record<SavingsGoal["source"], string> = {
  account: "Laatst geïmporteerd saldo van de gekoppelde rekening",
  manual: "Manueel ingegeven bedrag",
  none: "Nog geen bron voor het huidige bedrag",
};

export function SavingsPage({ api = DEFAULT_API }: { api?: SavingsApi }) {
  const goals = useLoad(api.goals);
  const accounts = useLoad(api.accounts);
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const input = draftToInput(draft);
    if (typeof input === "string") {
      setError(input);
      return;
    }
    setError(null);
    try {
      if (editingId === null) await api.create(input);
      else await api.update(editingId, input);
      setDraft(EMPTY_DRAFT);
      setEditingId(null);
      goals.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Opslaan mislukt.");
    }
  }

  async function onDelete(g: SavingsGoal) {
    if (!window.confirm(`Spaardoel "${g.name}" verwijderen?`)) return;
    try {
      await api.remove(g.id);
      goals.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verwijderen mislukt.");
    }
  }

  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((d) => ({ ...d, [key]: value }));
  const list = goals.data ?? [];

  return (
    <div className="stack">
      <ErrorAlert message={goals.error ?? error} />
      {goals.data && list.length === 0 ? <Empty>Nog geen spaardoelen.</Empty> : null}
      <div className="goal-grid">
        {list.map((g) => (
          <section key={g.id} className="card" aria-label={g.name}>
            <div className="card-header">
              <h2>{g.name}</h2>
              <span className="muted">{formatPercent(g.percent)}</span>
            </div>
            <ProgressBar percent={g.percent} label={`${g.name}: ${formatPercent(g.percent)}`} />
            <div className="goal-figures">
              <span>{formatAmount(g.current_amount, g.currency)}</span>
              <span className="muted">van {formatAmount(g.target_amount, g.currency)}</span>
            </div>
            <p className="hint">
              {SOURCE_TEXT[g.source]}
              {g.as_of ? ` (op ${formatDate(g.as_of)})` : ""}.
            </p>
            {g.target_date ? (
              <p className="hint">
                Doeldatum {formatDate(g.target_date)}
                {g.required_per_month
                  ? ` · nog ${formatAmount(g.required_per_month, g.currency)} per maand (${g.months_left} maand(en))`
                  : ""}
              </p>
            ) : null}
            <div className="actions">
              <button
                type="button"
                className="secondary small"
                onClick={() => {
                  setEditingId(g.id);
                  setDraft(draftFrom(g));
                }}
              >
                Wijzig
              </button>
              <button type="button" className="danger small" onClick={() => onDelete(g)}>
                Verwijder
              </button>
            </div>
          </section>
        ))}
      </div>

      <form className="card" onSubmit={onSubmit} aria-label="Spaardoel">
        <h2>{editingId === null ? "Nieuw spaardoel" : "Spaardoel wijzigen"}</h2>
        <div className="form-row">
          <label>
            Naam
            <input value={draft.name} onChange={(e) => set("name", e.target.value)} maxLength={100} required />
          </label>
          <label>
            Doelbedrag (€)
            <input
              value={draft.target}
              onChange={(e) => set("target", e.target.value)}
              inputMode="decimal"
              placeholder="10.000,00"
              required
            />
          </label>
          <label>
            Doeldatum (optioneel)
            <input type="date" value={draft.date} onChange={(e) => set("date", e.target.value)} />
          </label>
          <label>
            Huidig bedrag
            <select value={draft.source} onChange={(e) => set("source", e.target.value)}>
              <option value="">Nog niet</option>
              {(accounts.data ?? []).map((a) => (
                <option key={a.id} value={a.id}>
                  Saldo {a.name ?? "rekening"} ({a.iban_masked})
                </option>
              ))}
              <option value="manual">Manueel bedrag</option>
            </select>
          </label>
          {draft.source === "manual" ? (
            <label>
              Bedrag (€)
              <input
                value={draft.manual}
                onChange={(e) => set("manual", e.target.value)}
                inputMode="decimal"
                placeholder="0,00"
              />
            </label>
          ) : null}
          <button type="submit">{editingId === null ? "Toevoegen" : "Bewaren"}</button>
          {editingId !== null ? (
            <button
              type="button"
              className="secondary"
              onClick={() => {
                setEditingId(null);
                setDraft(EMPTY_DRAFT);
              }}
            >
              Annuleren
            </button>
          ) : null}
        </div>
      </form>
    </div>
  );
}
