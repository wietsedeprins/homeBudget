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
