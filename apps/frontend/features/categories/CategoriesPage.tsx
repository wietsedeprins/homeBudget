"use client";

import { type FormEvent, useState } from "react";

import { CategoryLabel, CategoryOptions, Empty, ErrorAlert, KIND_LABELS } from "@/components/ui";
import {
  type AmountSign,
  type Category,
  type CategoryKind,
  createCategory,
  createRule,
  deleteCategory,
  deleteRule,
  fetchCategories,
  fetchRules,
  type MatchType,
  type Rule,
  type RuleField,
  type RuleInput,
  updateCategory,
  updateRule,
} from "@/lib/api";
import { useLoad } from "@/lib/useLoad";

export const FIELD_LABELS: Record<RuleField, string> = {
  description: "Omschrijving",
  counterparty: "Tegenpartij",
  counterparty_iban: "Rekeningnummer tegenpartij",
  free_message: "Mededeling",
};

export const MATCH_LABELS: Record<MatchType, string> = {
  contains: "bevat",
  equals: "is gelijk aan",
  starts_with: "begint met",
  word: "bevat het woord",
};

const SIGN_LABELS: Record<AmountSign, string> = {
  any: "alle bedragen",
  debit: "enkel uitgaven",
  credit: "enkel inkomsten",
};

export type CategoriesApi = {
  categories: () => Promise<Category[]>;
  rules: () => Promise<Rule[]>;
  createCategory: typeof createCategory;
  updateCategory: typeof updateCategory;
  deleteCategory: typeof deleteCategory;
  createRule: typeof createRule;
  updateRule: typeof updateRule;
  deleteRule: typeof deleteRule;
};

const DEFAULT_API: CategoriesApi = {
  categories: () => fetchCategories(),
  rules: () => fetchRules(),
  createCategory,
  updateCategory,
  deleteCategory,
  createRule,
  updateRule,
  deleteRule,
};

const EMPTY_RULE = {
  category_id: "",
  field: "counterparty" as RuleField,
  match_type: "contains" as MatchType,
  pattern: "",
  amount_sign: "any" as AmountSign,
  priority: "100",
};

export function CategoriesPage({ api = DEFAULT_API }: { api?: CategoriesApi }) {
  const data = useLoad(() => Promise.all([api.categories(), api.rules()]));
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [newCat, setNewCat] = useState({ name: "", kind: "expense" as CategoryKind, color: "#237a7a" });
  const [rule, setRule] = useState(EMPTY_RULE);
  const [renaming, setRenaming] = useState<{ id: number; name: string; color: string } | null>(null);

  const categories = data.data?.[0] ?? [];
  const rules = data.data?.[1] ?? [];
  const ruleCount = new Map<number, number>();
  for (const r of rules) ruleCount.set(r.category_id, (ruleCount.get(r.category_id) ?? 0) + 1);
  const shownRules = filter ? rules.filter((r) => r.category_id === Number.parseInt(filter, 10)) : rules;

  async function run(action: () => Promise<unknown>, done?: string) {
    setError(null);
    setNotice(null);
    try {
      await action();
      data.reload();
      if (done) setNotice(done);
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Opslaan mislukt.");
      return false;
    }
  }

  async function onCreateCategory(event: FormEvent) {
    event.preventDefault();
    if (await run(() => api.createCategory({ ...newCat, name: newCat.name.trim() }), "Categorie toegevoegd.")) {
      setNewCat({ ...newCat, name: "" });
    }
  }

  async function onCreateRule(event: FormEvent) {
    event.preventDefault();
    if (!rule.category_id) {
      setError("Kies een categorie voor de regel.");
      return;
    }
    const input: RuleInput = {
      category_id: Number.parseInt(rule.category_id, 10),
      field: rule.field,
      match_type: rule.field === "counterparty_iban" ? "equals" : rule.match_type,
      pattern: rule.pattern.trim(),
      amount_sign: rule.amount_sign,
      priority: Number.parseInt(rule.priority, 10) || 0,
    };
    if (await run(() => api.createRule(input), "Regel toegevoegd; verrichtingen zijn opnieuw gecategoriseerd.")) {
      setRule({ ...EMPTY_RULE, category_id: rule.category_id });
    }
  }

  return (
    <div className="stack">
      <ErrorAlert message={data.error ?? error} />
      {notice ? (
        <p className="alert alert-ok" role="status">
          {notice}
        </p>
      ) : null}

      <section className="card">
        <h2>Categorieën</h2>
        <table className="table">
          <thead>
            <tr>
              <th>Naam</th>
              <th>Soort</th>
              <th className="num">Regels</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {categories.map((c) => (
              <tr key={c.id}>
                <td>
                  {renaming?.id === c.id ? (
                    <form
                      className="form-row"
                      onSubmit={(e) => {
                        e.preventDefault();
                        void run(() =>
                          api.updateCategory(c.id, { name: renaming.name.trim(), color: renaming.color }),
                        ).then((ok) => ok && setRenaming(null));
                      }}
                    >
                      <input
                        type="color"
                        aria-label="Kleur"
                        value={renaming.color}
                        onChange={(e) => setRenaming({ ...renaming, color: e.target.value })}
                      />
                      <input
                        aria-label="Nieuwe naam"
                        value={renaming.name}
                        onChange={(e) => setRenaming({ ...renaming, name: e.target.value })}
                        maxLength={60}
                      />
                      <button type="submit" className="small">
                        Bewaar
                      </button>
                      <button type="button" className="secondary small" onClick={() => setRenaming(null)}>
                        Annuleer
                      </button>
                    </form>
                  ) : (
                    <>
                      <CategoryLabel category={c} />
                      {c.is_system ? <span className="badge badge-muted"> standaard</span> : null}
                    </>
                  )}
                </td>
                <td>{KIND_LABELS[c.kind]}</td>
                <td className="num">
                  <button type="button" className="link-button" onClick={() => setFilter(String(c.id))}>
                    {ruleCount.get(c.id) ?? 0}
                  </button>
                </td>
                <td>
                  <div className="actions">
                    <button
                      type="button"
                      className="secondary small"
                      onClick={() => setRenaming({ id: c.id, name: c.name, color: c.color ?? "#9aa7b0" })}
                    >
                      Wijzig
                    </button>
                    {!c.is_system ? (
                      <button
                        type="button"
                        className="danger small"
                        onClick={() => {
                          if (
                            window.confirm(
                              `Categorie "${c.name}" verwijderen? Verrichtingen worden opnieuw automatisch gecategoriseerd.`,
                            )
                          ) {
                            void run(() => api.deleteCategory(c.id), "Categorie verwijderd.");
                          }
                        }}
                      >
                        Verwijder
                      </button>
                    ) : null}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <form className="form-row" onSubmit={onCreateCategory} aria-label="Nieuwe categorie" style={{ marginTop: "1rem" }}>
          <label>
            Naam nieuwe categorie
            <input
              value={newCat.name}
              onChange={(e) => setNewCat({ ...newCat, name: e.target.value })}
              maxLength={60}
              required
            />
          </label>
          <label>
            Soort
            <select
              value={newCat.kind}
              onChange={(e) => setNewCat({ ...newCat, kind: e.target.value as CategoryKind })}
            >
              <option value="expense">Uitgaven</option>
              <option value="income">Inkomsten</option>
              <option value="transfer">Overboeking (telt niet mee)</option>
            </select>
          </label>
          <label>
            Kleur
            <input type="color" value={newCat.color} onChange={(e) => setNewCat({ ...newCat, color: e.target.value })} />
          </label>
          <button type="submit">Toevoegen</button>
        </form>
      </section>

      <section className="card">
        <div className="card-header">
          <h2>Regels ({shownRules.length})</h2>
          <label className="inline">
            Toon
            <select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Regels filteren">
              <option value="">alle categorieën</option>
              <CategoryOptions categories={categories} />
            </select>
          </label>
        </div>
        <p className="hint">
          De actieve regel met de hoogste prioriteit wint. Manueel gekozen categorieën worden nooit
          overschreven. Regels op rekeningnummer tonen enkel het gemaskeerde nummer.
        </p>
        {shownRules.length === 0 ? (
          <Empty>Geen regels.</Empty>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Als</th>
                <th>Dan categorie</th>
                <th className="num">Prioriteit</th>
                <th>Actief</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {shownRules.map((r) => (
                <tr key={r.id}>
                  <td className="wrap">
                    {FIELD_LABELS[r.field]} {MATCH_LABELS[r.match_type]} <strong>“{r.pattern}”</strong>
                    <span className="sub">
                      {SIGN_LABELS[r.amount_sign]}
                      {r.is_system ? " · standaardregel" : ""}
                    </span>
                  </td>
                  <td>
                    <select
                      aria-label={`Categorie voor regel ${r.pattern}`}
                      value={r.category_id}
                      onChange={(e) =>
                        void run(() => api.updateRule(r.id, { category_id: Number.parseInt(e.target.value, 10) }))
                      }
                    >
                      <CategoryOptions categories={categories} />
                    </select>
                  </td>
                  <td className="num">{r.priority}</td>
                  <td>
                    <input
                      type="checkbox"
                      aria-label={`Regel ${r.pattern} actief`}
                      checked={r.is_active}
                      onChange={(e) => void run(() => api.updateRule(r.id, { is_active: e.target.checked }))}
                    />
                  </td>
                  <td>
                    {!r.is_system ? (
                      <div className="actions">
                        <button
                          type="button"
                          className="danger small"
                          onClick={() => {
                            if (window.confirm("Regel verwijderen?")) void run(() => api.deleteRule(r.id));
                          }}
                        >
                          Verwijder
                        </button>
                      </div>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        <form className="form-row" onSubmit={onCreateRule} aria-label="Nieuwe regel" style={{ marginTop: "1rem" }}>
          <label>
            Veld
            <select value={rule.field} onChange={(e) => setRule({ ...rule, field: e.target.value as RuleField })}>
              {Object.entries(FIELD_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {rule.field !== "counterparty_iban" ? (
            <label>
              Voorwaarde
              <select
                value={rule.match_type}
                onChange={(e) => setRule({ ...rule, match_type: e.target.value as MatchType })}
              >
                {Object.entries(MATCH_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          <label>
            {rule.field === "counterparty_iban" ? "Rekeningnummer (IBAN)" : "Tekst"}
            <input
              value={rule.pattern}
              onChange={(e) => setRule({ ...rule, pattern: e.target.value })}
              minLength={2}
              maxLength={200}
              required
            />
          </label>
          <label>
            Bedragen
            <select
              value={rule.amount_sign}
              onChange={(e) => setRule({ ...rule, amount_sign: e.target.value as AmountSign })}
            >
              {Object.entries(SIGN_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Categorie
            <select value={rule.category_id} onChange={(e) => setRule({ ...rule, category_id: e.target.value })} required>
              <option value="">Kies…</option>
              <CategoryOptions categories={categories} />
            </select>
          </label>
          <label>
            Prioriteit
            <input
              type="number"
              min={0}
              max={1000}
              value={rule.priority}
              onChange={(e) => setRule({ ...rule, priority: e.target.value })}
              style={{ width: "6rem" }}
            />
          </label>
          <button type="submit">Regel toevoegen</button>
        </form>
      </section>
    </div>
  );
}
