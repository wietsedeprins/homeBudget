/** Fictieve testgegevens voor componenttests (geen echte KBC-data). */
import type {
  Account,
  BudgetStatus,
  Category,
  ForecastReport,
  GroupSummary,
  Household,
  HouseholdCategories,
  HouseholdOverview,
  MemberShare,
  OpportunityReport,
  Recurring,
  SavingsGoal,
  SplitReport,
  Transaction,
} from "@/lib/api";

export const categories: Category[] = [
  {
    id: 1,
    name: "Boodschappen",
    kind: "expense",
    color: "#237a7a",
    is_system: true,
  },
  {
    id: 2,
    name: "Loon & uitkeringen",
    kind: "income",
    color: "#2e8b57",
    is_system: true,
  },
  { id: 3, name: "Hobby", kind: "expense", color: "#123456", is_system: false },
];

export const accounts: Account[] = [
  {
    id: 1,
    name: "Zichtrekening",
    iban_masked: "BE** **** **** 7034",
    currency: "EUR",
    kind: "checking",
    is_hidden: false,
    low_balance_threshold: null,
    provider: "kbc_csv",
    transaction_count: 3,
    last_balance: "1250.00",
    last_balance_date: "2026-12-15",
    owner_member_id: null,
    visibility: "shared",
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

export function notification(
  overrides: Partial<AppNotification> = {},
): AppNotification {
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

export function systemStatus(
  overrides: Partial<SystemStatus> = {},
): SystemStatus {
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
      files: [
        {
          name: "financeos-20261217-020000.fosbak",
          size: 1536,
          created_at: "2026-12-17T02:00:00Z",
        },
      ],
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

export function account(overrides: Partial<Account> = {}): Account {
  return { ...accounts[0], ...overrides };
}

export const savingsAccount = account({
  id: 2,
  name: "Spaarrekening",
  iban_masked: "BE** **** **** 9501",
  kind: "savings",
  last_balance: "5000.00",
});

export function opportunityReport(
  overrides: Partial<OpportunityReport> = {},
): OpportunityReport {
  return {
    scope_label: "Alle rekeningen",
    period_start: "2026-01-01",
    period_end: "2026-12-31",
    last_transaction_date: "2026-12-31",
    currency: "EUR",
    total_yearly: "768.00",
    dismissed_count: 1,
    method: ["Periode: de laatste 12 volledige maanden met gegevens."],
    opportunities: [
      {
        key: "category:6:2026-12",
        kind: "category_above_baseline",
        title: "Horeca: meer dan je gewoonlijk uitgeeft",
        explanation:
          "De laatste 3 maanden gaf je gemiddeld € 120,00 per maand uit aan Horeca.",
        confidence: "medium",
        monthly_saving: "60.00",
        yearly_saving: "720.00",
        currency: "EUR",
        evidence: [
          { label: "December 2026", amount: "120.00", text: null },
          { label: "Verschil per maand", amount: "60.00", text: null },
        ],
        link: "/transacties",
        dismissed: false,
      },
      {
        key: "price:3:17.99",
        kind: "price_increase",
        title: "Streamingdienst werd duurder",
        explanation: "De laatste betaling was € 17,99, de vorige € 13,99.",
        confidence: "high",
        monthly_saving: "4.00",
        yearly_saving: "48.00",
        currency: "EUR",
        evidence: [{ label: "Betalingen per jaar", amount: null, text: "12" }],
        link: "/abonnementen",
        dismissed: false,
      },
      {
        key: "bankcosts:2026-12",
        kind: "bank_costs",
        title: "€ 48,00 bankkosten in 12 maanden",
        explanation: "Vergelijk je bankformule.",
        confidence: "low",
        monthly_saving: null,
        yearly_saving: null,
        currency: "EUR",
        evidence: [],
        link: "/transacties",
        dismissed: false,
      },
      {
        key: "overlap:abc",
        kind: "subscription_overlap",
        title: "2 lopende betalingen in Abonnementen",
        explanation: "Heb je ze allemaal nodig?",
        confidence: "low",
        monthly_saving: "10.99",
        yearly_saving: "131.88",
        currency: "EUR",
        evidence: [],
        link: "/abonnementen",
        dismissed: true,
      },
    ],
    ...overrides,
  };
}

/** Fictieve voorspelling: zelfde cijfers als de backendtest (vertrekpunt € 1.000 op 30/11). */
export function forecastReport(
  overrides: Partial<ForecastReport> = {},
): ForecastReport {
  return {
    scope_label: "Alle rekeningen",
    currency: "EUR",
    horizon_days: 30,
    start_date: "2026-11-30",
    end_date: "2026-12-30",
    start_balance: "6000.00",
    end_balance: "7282.01",
    lowest_balance: "4842.01",
    lowest_date: "2026-12-24",
    expected_income: "2500.00",
    expected_fixed: "-917.99",
    expected_variable: "-300.00",
    is_stale: false,
    points: [
      { date: "2026-11-30", balance: "6000.00" },
      { date: "2026-12-01", balance: "5090.00" },
      { date: "2026-12-24", balance: "4842.01" },
      { date: "2026-12-30", balance: "7282.01" },
    ],
    accounts: [
      {
        account_id: 1,
        label: "Zichtrekening",
        kind: "checking",
        currency: "EUR",
        start_date: "2026-11-30",
        start_balance: "1000.00",
        expected_income: "2500.00",
        expected_fixed: "-917.99",
        expected_variable: "-300.00",
        variable_per_month: "-300.00",
        end_balance: "2282.01",
        lowest_balance: "-157.99",
        lowest_date: "2026-12-24",
        threshold: "0.00",
        threshold_is_default: true,
        below_threshold_date: "2026-12-09",
      },
      {
        account_id: 2,
        label: "Spaarrekening",
        kind: "savings",
        currency: "EUR",
        start_date: "2026-11-30",
        start_balance: "5000.00",
        expected_income: "0.00",
        expected_fixed: "0.00",
        expected_variable: "0.00",
        variable_per_month: "0.00",
        end_balance: "5000.00",
        lowest_balance: "5000.00",
        lowest_date: "2026-11-30",
        threshold: "0.00",
        threshold_is_default: true,
        below_threshold_date: null,
      },
    ],
    events: [
      {
        date: "2026-12-01",
        account_id: 1,
        account_label: "Zichtrekening",
        name: "Huur",
        amount: "-900.00",
        currency: "EUR",
        frequency: "monthly",
      },
      {
        date: "2026-12-05",
        account_id: 1,
        account_label: "Zichtrekening",
        name: "Netflix.com",
        amount: "-17.99",
        currency: "EUR",
        frequency: "monthly",
      },
      {
        date: "2026-12-25",
        account_id: 1,
        account_label: "Zichtrekening",
        name: "Werkgever Voorbeeld",
        amount: "2500.00",
        currency: "EUR",
        frequency: "monthly",
      },
    ],
    warnings: [
      {
        account_id: 1,
        account_label: "Zichtrekening",
        date: "2026-12-09",
        balance: "-157.99",
        threshold: "0.00",
        currency: "EUR",
      },
    ],
    skipped: [
      {
        label: "Derde rekening",
        reason: "Geen saldo in de geïmporteerde gegevens.",
      },
    ],
    method: [
      "Vertrekpunt: het laatst geïmporteerde saldo van elke rekening (geen live saldo).",
    ],
    ...overrides,
  };
}

// --- Gezin (Sprint 8), fictief -----------------------------------------------------------
export const household: Household = {
  split_mode: "equal",
  members: [
    { id: 1, name: "An", split_percent: "60.00", account_ids: [1], ibans: [] },
    {
      id: 2,
      name: "Bram",
      split_percent: "40.00",
      account_ids: [],
      ibans: [{ id: 5, iban_masked: "BE** **** **** 7803" }],
    },
  ],
};

const group = (
  key: string,
  label: string,
  member_id: number | null,
  income: string,
  expenses: string,
  net: string,
): GroupSummary => ({
  key,
  label,
  member_id,
  account_count: 1,
  income,
  expenses,
  net,
  top_categories: [{ name: "Boodschappen", amount: "100.00" }],
});

export const householdOverview: HouseholdOverview = {
  month: "2026-11-01",
  currency: "EUR",
  member_count: 2,
  groups: [
    group("member:1", "An", 1, "3000.00", "100.00", "2900.00"),
    group("member:2", "Bram", 2, "0.00", "0.00", "0.00"),
    group("joint", "Gezamenlijk", null, "0.00", "1400.00", "-1400.00"),
  ],
  total: group("total", "Gezin samen", null, "3000.00", "1500.00", "1500.00"),
  method: ["Per persoon: fictieve uitleg."],
};

export const householdCategories: HouseholdCategories = {
  months: ["2026-10-01", "2026-11-01"],
  currency: "EUR",
  groups: [
    { key: "member:1", label: "An" },
    { key: "joint", label: "Gezamenlijk" },
  ],
  categories: [
    {
      name: "Huur",
      monthly: ["1000.00", "1000.00"],
      total: "2000.00",
      average: "1000.00",
      by_group: { joint: "2000.00" },
    },
    {
      name: "Boodschappen",
      monthly: ["500.00", "500.00"],
      total: "1000.00",
      average: "500.00",
      by_group: { "member:1": "200.00", joint: "800.00" },
    },
  ],
  monthly_totals: ["1500.00", "1500.00"],
  total: "3000.00",
};

const share = (
  member_id: number,
  name: string,
  contributed: string,
  expected: string,
  difference: string,
): MemberShare => ({ member_id, name, share_percent: "50.00", contributed, expected, difference });

export const householdSplit: SplitReport = {
  mode: "equal",
  mode_label: "Gelijk verdeeld",
  currency: "EUR",
  joint_account_count: 1,
  months: [
    {
      month: "2026-11-01",
      joint_expenses: "1400.00",
      other_deposits: "0.00",
      mode_used: "equal",
      members: [share(1, "An", "800.00", "700.00", "100.00"), share(2, "Bram", "600.00", "700.00", "-100.00")],
    },
  ],
  totals: [share(1, "An", "800.00", "700.00", "100.00"), share(2, "Bram", "600.00", "700.00", "-100.00")],
  joint_expenses: "1400.00",
  notes: [],
  method: ["Verwacht aandeel: fictieve uitleg."],
};
