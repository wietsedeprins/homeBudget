/** Fictieve testgegevens voor componenttests (geen echte KBC-data). */
import type { Account, BudgetStatus, Category, Recurring, SavingsGoal, Transaction } from "@/lib/api";

export const categories: Category[] = [
  { id: 1, name: "Boodschappen", kind: "expense", color: "#237a7a", is_system: true },
  { id: 2, name: "Loon & uitkeringen", kind: "income", color: "#2e8b57", is_system: true },
  { id: 3, name: "Hobby", kind: "expense", color: "#123456", is_system: false },
];

export const accounts: Account[] = [
  {
    id: 1,
    name: "Zichtrekening",
    iban_masked: "BE** **** **** 7034",
    currency: "EUR",
    provider: "kbc_csv",
    transaction_count: 3,
    last_balance: "1250.00",
    last_balance_date: "2026-12-15",
  },
];

export function transaction(overrides: Partial<Transaction> = {}): Transaction {
  return {
    id: 1,
    account_id: 1,
    booking_date: "2026-12-02",
    value_date: "2026-12-02",
    description: "BETALING DEBETKAART",
    counterparty: "Supermarkt Voorbeeld",
    counterparty_iban_masked: null,
    structured_reference: null,
    free_message: null,
    amount: "-42.10",
    balance_after: null,
    currency: "EUR",
    transaction_type: "debit",
    source: "kbc_csv",
    import_id: 1,
    category_id: 1,
    category_source: "rule",
    is_recurring: false,
    recurring_id: null,
    ...overrides,
  };
}

export const budgetStatus: BudgetStatus = {
  budget_id: 5,
  category_id: 1,
  category_name: "Boodschappen",
  month: "2026-12-01",
  currency: "EUR",
  amount: "400.00",
  spent: "340.00",
  remaining: "60.00",
  percent_used: "85.0",
  status: "warning",
};

export const recurring: Recurring = {
  id: 9,
  account_id: 1,
  name: "Streamingdienst Voorbeeld",
  category_id: 1,
  frequency: "monthly",
  average_amount: "-13.99",
  last_amount: "-15.99",
  previous_amount: "-13.99",
  price_changed: true,
  currency: "EUR",
  occurrences: 4,
  first_date: "2026-09-05",
  last_date: "2026-12-05",
  next_expected_date: "2027-01-05",
  status: "detected",
};

export const goal: SavingsGoal = {
  id: 3,
  name: "Buffer",
  target_amount: "10000.00",
  currency: "EUR",
  target_date: "2027-12-31",
  account_id: 1,
  current_amount: "6000.00",
  source: "account",
  as_of: "2026-12-02",
  remaining: "4000.00",
  percent: "60.0",
  months_left: 7,
  required_per_month: "571.43",
};

// --- Sprint 5 ---------------------------------------------------------------------------------
import type { AppNotification, Report, SystemStatus } from "@/lib/api";

export function notification(overrides: Partial<AppNotification> = {}): AppNotification {
  return {
    id: 1,
    kind: "budget_over",
    severity: "warning",
    title: "Budget Boodschappen overschreden",
    body: "December 2026: € 180,00 besteed van € 150,00.",
    link: "/budgetten",
    created_at: "2026-12-17T08:05:00Z",
    read_at: null,
    ...overrides,
  };
}

export const report: Report = {
  id: 7,
  kind: "monthly",
  period_start: "2026-11-01",
  period_end: "2026-11-30",
  title: "Maandrapport november 2026",
  created_at: "2026-12-17T05:00:00Z",
  content: {
    month: "2026-11",
    title: "Maandrapport november 2026",
    meta: {
      last_import_at: "2026-12-16T19:30:00Z",
      first_transaction_date: "2026-09-01",
      last_transaction_date: "2026-12-15",
    },
    summary: {
      currency: "EUR",
      partial_month: false,
      income: "2800.00",
      expenses: "1084.39",
      net: "1715.61",
      previous_net: "-13.99",
      transaction_count: 4,
      uncategorized_count: 1,
    },
    top_expense_categories: [
      { category: "Wonen", kind: "expense", total: "-950.00", count: 1 },
      { category: "Boodschappen", kind: "expense", total: "-120.40", count: 1 },
    ],
    budgets: [
      {
        category: "Boodschappen",
        amount: "150.00",
        spent: "120.40",
        remaining: "29.60",
        percent_used: "80.3",
        status: "warning",
        currency: "EUR",
      },
    ],
    recurring_changes: [
      {
        name: "NETFLIX",
        last_amount: "-15.99",
        previous_amount: "-13.99",
        currency: "EUR",
        last_date: "2026-11-15",
      },
    ],
    insights: [
      {
        kind: "budget_warning",
        severity: "warning",
        title: "Budget Boodschappen bijna op",
        detail: "€ 120,40 van € 150,00 (80,3 %).",
      },
    ],
  },
};

export function systemStatus(overrides: Partial<SystemStatus> = {}): SystemStatus {
  return {
    scheduler_enabled: true,
    auto_import: true,
    import_dir: "/data/imports",
    import_scan_minutes: 5,
    timezone: "Europe/Brussels",
    last_import_at: "2026-12-16T19:30:00Z",
    last_import_scan: {
      id: 3,
      job: "import_scan",
      label: "Importdetectie",
      status: "ok",
      message: "0 nieuw bestand(en) ingelezen, 0 mislukt, 1 al gekend",
      started_at: "2026-12-17T09:00:00Z",
      finished_at: "2026-12-17T09:00:01Z",
    },
    backups: {
      configured: true,
      directory: "/data/backups",
      interval_hours: 24,
      keep: 14,
      restore_test_days: 7,
      files: [{ name: "financeos-20261217-020000.fosbak", size: 1536, created_at: "2026-12-17T02:00:00Z" }],
      last_backup: {
        id: 2,
        job: "backup",
        label: "Back-up",
        status: "ok",
        message: "financeos-20261217-020000.fosbak gemaakt",
        started_at: "2026-12-17T02:00:00Z",
        finished_at: "2026-12-17T02:00:03Z",
      },
      last_restore_test: null,
    },
    recent_jobs: [],
    ...overrides,
  };
}
