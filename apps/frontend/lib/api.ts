/**
 * Client voor de FinanceOS-backend. De browser praat via de eigen frontend (`/api/backend`),
 * die doorstuurt naar de backend; zo blijft de sessiecookie HttpOnly en SameSite=Strict.
 * Er bestaat geen enkele actie richting de bank: wijzigingen gelden enkel lokale gegevens
 * (categorieën, regels, budgetten, spaardoelen).
 */

export const API_URL = "/api/backend";

/** Event dat afgevuurd wordt als de sessie verlopen is (de AuthGate toont dan de login). */
export const UNAUTHORIZED_EVENT = "financeos:unauthorized";

/** Event na het (on)gelezen markeren van meldingen, zodat de badge meteen bijwerkt. */
export const NOTIFICATIONS_CHANGED_EVENT = "financeos:notifications-changed";

export type ReadinessStatus = {
  status: "ok" | "unavailable";
  database: "ok" | "unavailable";
  migration_revision: string | null;
};

export type BackendState =
  | { kind: "ok"; revision: string | null }
  | { kind: "degraded" }
  | { kind: "offline" };

export type ImportIssue = { row: number | null; column: string | null; message: string };

export type ImportRecord = {
  id: number;
  filename: string;
  status: "completed" | "failed";
  period_start: string | null;
  period_end: string | null;
  rows_total: number;
  rows_imported: number;
  rows_duplicate: number;
  rows_error: number;
  errors: ImportIssue[];
  warnings: ImportIssue[];
  created_at: string;
};

export type AccountKind = "checking" | "savings" | "joint" | "other";

export const ACCOUNT_KIND_LABELS: Record<AccountKind, string> = {
  checking: "Zichtrekening",
  savings: "Spaarrekening",
  joint: "Gezamenlijke rekening",
  other: "Andere",
};

export const ACCOUNT_KIND_GROUPS: Record<AccountKind, string> = {
  checking: "Zichtrekeningen",
  savings: "Spaarrekeningen",
  joint: "Gezamenlijke rekeningen",
  other: "Andere rekeningen",
};

export type Account = {
  id: number;
  name: string | null;
  iban_masked: string;
  currency: string;
  kind: AccountKind;
  /** Verborgen rekeningen tellen niet mee in overzicht, budgetten, besparingen en Claude. */
  is_hidden: boolean;
  /** Cashflowwaarschuwing onder dit saldo (decimale string); null = € 0. */
  low_balance_threshold: string | null;
  provider: string;
  transaction_count: number;
  /** Decimale string, bv. "2519.55" */
  last_balance: string | null;
  last_balance_date: string | null;
  /** Gezinslid aan wie de rekening toebehoort (Sprint 8); null = niet toegewezen. */
  owner_member_id: number | null;
  /** Sprint 11: "private" = enkel de eigenaar ziet details, de rest van het gezin enkel totalen. */
  visibility: AccountVisibility;
};

export type AccountVisibility = "shared" | "private";

export type DataFreshness = {
  first_transaction_date: string | null;
  last_transaction_date: string | null;
  last_import_at: string | null;
};

export type CategoryTotal = {
  category_id: number | null;
  name: string;
  kind: "income" | "expense" | "transfer";
  total: string;
  count: number;
  previous_total: string;
  change: string;
};

export type MonthlySummary = {
  month: string;
  currency: string;
  income: string;
  expenses: string;
  net: string;
  transfers: string;
  transaction_count: number;
  uncategorized_count: number;
  previous_month: string;
  previous_income: string;
  previous_expenses: string;
  categories: CategoryTotal[];
  data: DataFreshness;
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

type FetchImpl = typeof fetch;

async function getJson<T>(path: string, fetchImpl: FetchImpl, baseUrl: string): Promise<T> {
  const res = await fetchImpl(`${baseUrl}${path}`, { cache: "no-store" });
  if (!res.ok) throw await apiError(res);
  return (await res.json()) as T;
}

async function apiError(res: Response): Promise<ApiError> {
  if (res.status === 401 && typeof window !== "undefined") {
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  }
  return new ApiError(await errorMessage(res), res.status);
}

async function errorMessage(res: Response): Promise<string> {
  try {
    const body = (await res.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) return "Ongeldige invoer.";
  } catch {
    // geen JSON
  }
  return `Serverfout (${res.status})`;
}

/** Wijzigend verzoek met JSON-body; geeft `undefined` terug bij 204. */
export async function sendJson<T>(
  method: "POST" | "PATCH" | "DELETE",
  path: string,
  body?: unknown,
  fetchImpl: FetchImpl = fetch,
  baseUrl: string = API_URL,
): Promise<T> {
  const res = await fetchImpl(`${baseUrl}${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store",
  });
  if (!res.ok) throw await apiError(res);
  return (res.status === 204 ? undefined : await res.json()) as T;
}

/** Querystring zonder lege waarden. */
export function query(params: Record<string, string | number | boolean | null | undefined>): string {
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "" || value === false) continue;
    qs.set(key, String(value));
  }
  const text = qs.toString();
  return text ? `?${text}` : "";
}

export async function fetchBackendState(
  fetchImpl: FetchImpl = fetch,
  baseUrl: string = API_URL,
): Promise<BackendState> {
  try {
    const res = await fetchImpl(`${baseUrl}/health/ready`, { cache: "no-store" });
    const body = (await res.json()) as ReadinessStatus;
    if (res.ok && body.status === "ok") {
      return { kind: "ok", revision: body.migration_revision };
    }
    return { kind: "degraded" };
  } catch {
    return { kind: "offline" };
  }
}

/** Omgeving van de backend (development | test | production); null als onbekend. */
export async function fetchEnvironment(
  fetchImpl: FetchImpl = fetch,
  baseUrl: string = API_URL,
): Promise<string | null> {
  try {
    const res = await fetchImpl(`${baseUrl}/health`, { cache: "no-store" });
    if (!res.ok) return null;
    const body = (await res.json()) as { environment?: unknown };
    return typeof body.environment === "string" ? body.environment : null;
  } catch {
    return null;
  }
}

export function fetchImports(fetchImpl: FetchImpl = fetch, baseUrl: string = API_URL) {
  return getJson<ImportRecord[]>("/imports", fetchImpl, baseUrl);
}

export function fetchAccounts(fetchImpl: FetchImpl = fetch, baseUrl: string = API_URL) {
  return getJson<Account[]>("/accounts", fetchImpl, baseUrl);
}

export async function uploadImport(
  file: File,
  fetchImpl: FetchImpl = fetch,
  baseUrl: string = API_URL,
): Promise<ImportRecord> {
  const form = new FormData();
  form.append("file", file);
  form.append("provider", "kbc_csv");
  const res = await fetchImpl(`${baseUrl}/imports`, { method: "POST", body: form });
  if (!res.ok) throw await apiError(res);
  return (await res.json()) as ImportRecord;
}

/**
 * Rekeningkeuze voor analyses: "" = alle zichtbare rekeningen, "kind:savings" = een soort,
 * "account:3" = één rekening.
 */
export type AccountScope = string;

export function scopeParams(scope: AccountScope = ""): {
  account_id?: number;
  account_kind?: string;
} {
  if (scope.startsWith("account:")) return { account_id: Number.parseInt(scope.slice(8), 10) };
  if (scope.startsWith("kind:")) return { account_kind: scope.slice(5) };
  return {};
}

/** Rekeningen die binnen een keuze vallen (zelfde regels als de backend). */
export function accountsInScope(accounts: Account[], scope: AccountScope = ""): Account[] {
  const { account_id, account_kind } = scopeParams(scope);
  if (account_id !== undefined) return accounts.filter((a) => a.id === account_id);
  if (account_kind) return accounts.filter((a) => a.kind === account_kind && !a.is_hidden);
  return accounts.filter((a) => !a.is_hidden);
}

export const updateAccount = (
  id: number,
  changes: {
    name?: string | null;
    kind?: AccountKind;
    is_hidden?: boolean;
    low_balance_threshold?: string | null;
    owner_member_id?: number | null;
    visibility?: AccountVisibility;
  },
) => sendJson<Account>("PATCH", `/accounts/${id}`, changes);

export function fetchMonthlySummary(
  scope: AccountScope = "",
  fetchImpl: FetchImpl = fetch,
  baseUrl: string = API_URL,
) {
  return getJson<MonthlySummary>(`/summary/monthly${query(scopeParams(scope))}`, fetchImpl, baseUrl);
}

// --- Authenticatie ----------------------------------------------------------------------------
export type Role = "admin" | "member";
export type AuthStatus = {
  setup_required: boolean;
  authenticated: boolean;
  username: string | null;
  /** Sprint 11: gezin en rol van de aangemelde gebruiker (ontbreekt bij oudere backends). */
  user_id?: number | null;
  household_name?: string | null;
  role?: Role | null;
  member_id?: number | null;
  /** Sprint 12 (publieke dienst). */
  registration_open?: boolean;
  email?: string | null;
  email_verified?: boolean;
  two_factor_enabled?: boolean;
  two_factor_setup_required?: boolean;
  /** Wachtwoord klopt, code uit de authenticator-app nodig (``challenge`` meesturen). */
  two_factor_pending?: boolean;
  challenge?: string | null;
  read_only?: boolean;
};
export type Credentials = { username: string; password: string };

export const fetchAuthStatus = (fetchImpl: FetchImpl = fetch) =>
  getJson<AuthStatus>("/auth/status", fetchImpl, API_URL);
export const setupUser = (c: Credentials) => sendJson<AuthStatus>("POST", "/auth/setup", c);
export const login = (c: Credentials) => sendJson<AuthStatus>("POST", "/auth/login", c);
export const logout = () => sendJson<void>("POST", "/auth/logout");
export const loginTotp = (challenge: string, code: string) =>
  sendJson<AuthStatus>("POST", "/auth/login/totp", { challenge, code });

// --- Publieke dienst (Sprint 12) --------------------------------------------------------------
export type Message = { message: string };
export type Registration = {
  household_name: string;
  username: string;
  email: string;
  password: string;
  accept_terms: boolean;
};
export type PublicPlan = {
  code: string;
  name: string;
  /** Decimale string. */
  price_month: string;
  currency: string;
  max_users: number;
  max_accounts: number | null;
};
export type PublicInfo = {
  public: boolean;
  registration_open: boolean;
  billing: boolean;
  trial_days: number;
  operator_name: string;
  contact_email: string;
  plans: PublicPlan[];
};

export const fetchPublicInfo = (fetchImpl: FetchImpl = fetch) =>
  getJson<PublicInfo>("/public/info", fetchImpl, API_URL);
export const register = (body: Registration) =>
  sendJson<Message>("POST", "/auth/register", body);
export const verifyEmail = (token: string) =>
  sendJson<Message>("POST", "/auth/verify-email", { token });
export const resendVerification = (email: string) =>
  sendJson<Message>("POST", "/auth/resend-verification", { email });
export const forgotPassword = (email: string) =>
  sendJson<Message>("POST", "/auth/forgot-password", { email });
export const resetPassword = (token: string, password: string) =>
  sendJson<Message>("POST", "/auth/reset-password", { token, password });

export type AccountInfo = {
  username: string;
  email: string | null;
  email_verified: boolean;
  two_factor_enabled: boolean;
  recovery_codes_left: number;
};
export type TotpSetup = { secret: string; otpauth_uri: string };
export type RecoveryCodes = { recovery_codes: string[] };

export const fetchAccount = (fetchImpl: FetchImpl = fetch) =>
  getJson<AccountInfo>("/account", fetchImpl, API_URL);
export const changeEmail = (email: string, password: string) =>
  sendJson<AccountInfo>("POST", "/account/email", { email, password });
export const changePassword = (current_password: string, new_password: string) =>
  sendJson<AccountInfo>("POST", "/account/password", { current_password, new_password });
export const startTotpSetup = (password: string) =>
  sendJson<TotpSetup>("POST", "/account/2fa/setup", { password });
export const enableTotp = (code: string) =>
  sendJson<RecoveryCodes>("POST", "/account/2fa/enable", { code });
export const disableTotp = (password: string, code: string) =>
  sendJson<AccountInfo>("POST", "/account/2fa/disable", { password, code });
export const renewRecoveryCodes = (password: string, code: string) =>
  sendJson<RecoveryCodes>("POST", "/account/2fa/recovery-codes", { password, code });

export type BillingStatus =
  | "free"
  | "trialing"
  | "active"
  | "past_due"
  | "canceled"
  | "expired";
export type Billing = {
  enabled: boolean;
  status: BillingStatus;
  read_only: boolean;
  plan: PublicPlan | null;
  trial_ends_at: string | null;
  current_period_end: string | null;
  access_until: string | null;
  users: number;
  accounts: number;
  plans: PublicPlan[];
};

export const fetchBilling = (fetchImpl: FetchImpl = fetch) =>
  getJson<Billing>("/billing", fetchImpl, API_URL);
export const startCheckout = (plan: string) =>
  sendJson<{ checkout_url: string | null }>("POST", "/billing/checkout", { plan });
export const cancelBilling = () => sendJson<void>("POST", "/billing/cancel");

// --- Gebruikers en uitnodigingen (Sprint 11) ---------------------------------------------------
export type InvitationInfo = { household_name: string; role: Role };
export type AcceptInvitation = Credentials & { token: string };

export const fetchInvitationInfo = (token: string, fetchImpl: FetchImpl = fetch) =>
  getJson<InvitationInfo>(`/auth/invitation${query({ token })}`, fetchImpl, API_URL);
export const acceptInvitation = (body: AcceptInvitation) =>
  sendJson<AuthStatus>("POST", "/auth/accept-invitation", body);

export type HouseholdUser = {
  id: number;
  username: string;
  role: Role;
  member_id: number | null;
  is_me: boolean;
  last_login_at: string | null;
};
export type Invitation = { id: number; role: Role; created_at: string; expires_at: string };
export type CreatedInvitation = Invitation & { token: string; valid_days: number };

export const fetchUsers = (fetchImpl: FetchImpl = fetch) =>
  getJson<HouseholdUser[]>("/users", fetchImpl, API_URL);
export const updateUser = (
  id: number,
  changes: { role?: Role; member_id?: number; unlink_member?: boolean },
) => sendJson<HouseholdUser>("PATCH", `/users/${id}`, changes);
export const removeUser = (id: number) => sendJson<void>("DELETE", `/users/${id}`);
export const fetchInvitations = (fetchImpl: FetchImpl = fetch) =>
  getJson<Invitation[]>("/users/invitations", fetchImpl, API_URL);
export const createInvitation = (role: Role) =>
  sendJson<CreatedInvitation>("POST", "/users/invitations", { role });
export const revokeInvitation = (id: number) => sendJson<void>("DELETE", `/users/invitations/${id}`);

// --- Verrichtingen ----------------------------------------------------------------------------
export type Transaction = {
  id: number;
  account_id: number;
  booking_date: string;
  value_date: string | null;
  description: string;
  counterparty: string | null;
  counterparty_iban_masked: string | null;
  structured_reference: string | null;
  free_message: string | null;
  amount: string;
  balance_after: string | null;
  currency: string;
  transaction_type: "credit" | "debit";
  source: string;
  import_id: number;
  category_id: number | null;
  category_source: "rule" | "manual" | "internal" | null;
  is_recurring: boolean;
  recurring_id: number | null;
};

export type TransactionPage = { items: Transaction[]; total: number; limit: number; offset: number };

export type TransactionFilters = {
  account_id?: number | null;
  account_kind?: string;
  date_from?: string;
  date_to?: string;
  q?: string;
  category_id?: number | null;
  uncategorized?: boolean;
  recurring?: boolean;
  limit?: number;
  offset?: number;
};

export const fetchTransactions = (filters: TransactionFilters = {}, fetchImpl: FetchImpl = fetch) =>
  getJson<TransactionPage>(`/transactions${query(filters)}`, fetchImpl, API_URL);

export const setTransactionCategory = (id: number, categoryId: number | null, createRule = false) =>
  sendJson<Transaction>("PATCH", `/transactions/${id}`, {
    category_id: categoryId,
    create_rule: createRule,
  });

// --- Categorieën en regels --------------------------------------------------------------------
export type CategoryKind = "income" | "expense" | "transfer";
export type Category = {
  id: number;
  name: string;
  kind: CategoryKind;
  color: string | null;
  is_system: boolean;
};

export type RuleField = "description" | "counterparty" | "counterparty_iban" | "free_message";
export type MatchType = "contains" | "equals" | "starts_with" | "word";
export type AmountSign = "any" | "credit" | "debit";
export type Rule = {
  id: number;
  category_id: number;
  field: RuleField;
  match_type: MatchType;
  pattern: string;
  amount_sign: AmountSign;
  priority: number;
  is_active: boolean;
  is_system: boolean;
};
export type RuleInput = {
  category_id: number;
  field: RuleField;
  match_type: MatchType;
  pattern: string;
  amount_sign: AmountSign;
  priority: number;
};

export const fetchCategories = (fetchImpl: FetchImpl = fetch) =>
  getJson<Category[]>("/categories", fetchImpl, API_URL);
export const createCategory = (c: { name: string; kind: CategoryKind; color?: string | null }) =>
  sendJson<Category>("POST", "/categories", c);
export const updateCategory = (id: number, c: { name?: string; color?: string | null }) =>
  sendJson<Category>("PATCH", `/categories/${id}`, c);
export const deleteCategory = (id: number) => sendJson<void>("DELETE", `/categories/${id}`);

export const fetchRules = (fetchImpl: FetchImpl = fetch) =>
  getJson<Rule[]>("/rules", fetchImpl, API_URL);
export const createRule = (r: RuleInput) => sendJson<Rule>("POST", "/rules", r);
export const updateRule = (
  id: number,
  r: { category_id?: number; priority?: number; is_active?: boolean },
) => sendJson<Rule>("PATCH", `/rules/${id}`, r);
export const deleteRule = (id: number) => sendJson<void>("DELETE", `/rules/${id}`);

// --- Terugkerende betalingen ------------------------------------------------------------------
export type Frequency = "weekly" | "monthly" | "quarterly" | "yearly";
export type RecurringStatus = "detected" | "confirmed" | "ignored";
export type Recurring = {
  id: number;
  account_id: number;
  name: string;
  category_id: number | null;
  frequency: Frequency;
  average_amount: string;
  last_amount: string;
  previous_amount: string | null;
  price_changed: boolean;
  currency: string;
  occurrences: number;
  first_date: string;
  last_date: string;
  next_expected_date: string;
  status: RecurringStatus;
};

export const fetchRecurring = (
  status?: RecurringStatus,
  fetchImpl: FetchImpl = fetch,
  scope: AccountScope = "",
) => getJson<Recurring[]>(`/recurring${query({ status, ...scopeParams(scope) })}`, fetchImpl, API_URL);
export const updateRecurring = (id: number, status: RecurringStatus) =>
  sendJson<Recurring>("PATCH", `/recurring/${id}`, { status });

// --- Budgetten ---------------------------------------------------------------------------------
export type Budget = {
  id: number;
  category_id: number;
  amount: string;
  currency: string;
  start_month: string;
  end_month: string | null;
};
export type BudgetStatus = {
  budget_id: number;
  category_id: number;
  category_name: string;
  month: string;
  currency: string;
  amount: string;
  spent: string;
  remaining: string;
  percent_used: string;
  status: "ok" | "warning" | "over";
};

export const fetchBudgets = (fetchImpl: FetchImpl = fetch) =>
  getJson<Budget[]>("/budgets", fetchImpl, API_URL);
export const fetchBudgetStatus = (month?: string, scope: AccountScope = "", fetchImpl: FetchImpl = fetch) =>
  getJson<BudgetStatus[]>(`/budgets/status${query({ month, ...scopeParams(scope) })}`, fetchImpl, API_URL);
export const createBudget = (b: {
  category_id: number;
  amount: string;
  start_month: string;
  end_month?: string | null;
}) => sendJson<Budget>("POST", "/budgets", b);
export const updateBudget = (id: number, b: { amount?: string; end_month?: string | null }) =>
  sendJson<Budget>("PATCH", `/budgets/${id}`, b);
export const deleteBudget = (id: number) => sendJson<void>("DELETE", `/budgets/${id}`);

// --- Spaardoelen ------------------------------------------------------------------------------
export type SavingsGoal = {
  id: number;
  name: string;
  target_amount: string;
  currency: string;
  target_date: string | null;
  account_id: number | null;
  current_amount: string;
  source: "account" | "manual" | "none";
  as_of: string | null;
  remaining: string;
  percent: string;
  months_left: number | null;
  required_per_month: string | null;
};
export type SavingsGoalInput = {
  name: string;
  target_amount: string;
  target_date: string | null;
  account_id: number | null;
  manual_amount: string | null;
};

export const fetchSavingsGoals = (fetchImpl: FetchImpl = fetch) =>
  getJson<SavingsGoal[]>("/savings-goals", fetchImpl, API_URL);
export const createSavingsGoal = (g: SavingsGoalInput) =>
  sendJson<SavingsGoal>("POST", "/savings-goals", g);
export const updateSavingsGoal = (id: number, g: Partial<SavingsGoalInput>) =>
  sendJson<SavingsGoal>("PATCH", `/savings-goals/${id}`, g);
export const deleteSavingsGoal = (id: number) => sendJson<void>("DELETE", `/savings-goals/${id}`);

// --- Maandreeks -------------------------------------------------------------------------------
export type MonthTotals = { month: string; income: string; expenses: string; net: string };
export type Series = { currency: string; months: MonthTotals[]; data: DataFreshness };

export const fetchSeries = (months = 12, scope: AccountScope = "", fetchImpl: FetchImpl = fetch) =>
  getJson<Series>(`/summary/series${query({ months, ...scopeParams(scope) })}`, fetchImpl, API_URL);
export const fetchMonthSummary = (month?: string, scope: AccountScope = "", fetchImpl: FetchImpl = fetch) =>
  getJson<MonthlySummary>(`/summary/monthly${query({ month, ...scopeParams(scope) })}`, fetchImpl, API_URL);

// --- Meldingen (Sprint 5) ---------------------------------------------------------------------
export type Severity = "info" | "warning" | "error";
export type AppNotification = {
  id: number;
  kind: string;
  severity: Severity;
  title: string;
  body: string;
  /** Interne link naar de relevante pagina, bv. "/budgetten". */
  link: string | null;
  created_at: string;
  read_at: string | null;
};
export type NotificationList = { unread: number; items: AppNotification[] };

export const fetchNotifications = (unreadOnly = false, fetchImpl: FetchImpl = fetch) =>
  getJson<NotificationList>(
    `/notifications${query({ unread_only: unreadOnly || undefined })}`,
    fetchImpl,
    API_URL,
  );
export const fetchUnreadCount = (fetchImpl: FetchImpl = fetch) =>
  getJson<{ unread: number }>("/notifications/unread-count", fetchImpl, API_URL);
export const markNotificationRead = (id: number) =>
  sendJson<{ updated: number }>("POST", `/notifications/${id}/read`);
export const markAllNotificationsRead = () =>
  sendJson<{ updated: number }>("POST", "/notifications/read-all");

// --- Bewaarde rapporten -----------------------------------------------------------------------
export type ReportSummary = {
  id: number;
  kind: string;
  period_start: string;
  period_end: string;
  title: string;
  created_at: string;
};
export type ReportCategory = { category: string; kind: CategoryKind; total: string; count: number };
export type ReportBudget = {
  category: string;
  amount: string;
  spent: string;
  remaining: string;
  percent_used: string;
  status: "ok" | "warning" | "over";
  currency: string;
};
export type ReportInsight = {
  kind: string;
  severity: "info" | "warning";
  title: string;
  detail: string;
};
export type ReportRecurringChange = {
  name: string;
  last_amount: string;
  previous_amount: string | null;
  currency: string;
  last_date: string;
};
export type ReportContent = {
  month: string;
  title: string;
  meta: { last_import_at: string | null; first_transaction_date: string | null; last_transaction_date: string | null };
  summary: {
    currency: string;
    partial_month: boolean;
    income: string;
    expenses: string;
    net: string;
    previous_net: string;
    transaction_count: number;
    uncategorized_count: number;
  };
  top_expense_categories: ReportCategory[];
  budgets: ReportBudget[];
  recurring_changes: ReportRecurringChange[];
  insights: ReportInsight[];
};
export type Report = ReportSummary & { content: ReportContent };

export const fetchReports = (fetchImpl: FetchImpl = fetch) =>
  getJson<ReportSummary[]>("/reports", fetchImpl, API_URL);
export const fetchReport = (id: number, fetchImpl: FetchImpl = fetch) =>
  getJson<Report>(`/reports/${id}`, fetchImpl, API_URL);
export const createMonthlyReport = (month: string) =>
  sendJson<Report>("POST", `/reports/monthly${query({ month })}`);
export const reportMarkdownUrl = (id: number) => `${API_URL}/reports/${id}/markdown`;

// --- Systeem: importdetectie en back-ups ------------------------------------------------------
export type JobRun = {
  id: number;
  job: string;
  label: string;
  status: "running" | "ok" | "failed";
  message: string;
  started_at: string;
  finished_at: string | null;
};
export type BackupFile = { name: string; size: number; created_at: string };
export type SystemStatus = {
  scheduler_enabled: boolean;
  auto_import: boolean;
  import_dir: string;
  import_scan_minutes: number;
  timezone: string;
  last_import_at: string | null;
  last_import_scan: JobRun | null;
  backups: {
    configured: boolean;
    directory: string;
    interval_hours: number;
    keep: number;
    restore_test_days: number;
    files: BackupFile[];
    last_backup: JobRun | null;
    last_restore_test: JobRun | null;
  };
  recent_jobs: JobRun[];
};

export const fetchSystemStatus = (fetchImpl: FetchImpl = fetch) =>
  getJson<SystemStatus>("/system/status", fetchImpl, API_URL);
export const runImportScan = () => sendJson<JobRun>("POST", "/system/import-scan");
export const runBackup = () => sendJson<JobRun>("POST", "/system/backup");
export const runRestoreTest = () => sendJson<JobRun>("POST", "/system/restore-test");

// --- Besparingskansen (Sprint 6) ----------------------------------------------------------------
export type Confidence = "high" | "medium" | "low";
export type Evidence = { label: string; amount: string | null; text: string | null };
export type Opportunity = {
  key: string;
  kind: string;
  title: string;
  explanation: string;
  confidence: Confidence;
  monthly_saving: string | null;
  yearly_saving: string | null;
  currency: string;
  evidence: Evidence[];
  link: string;
  dismissed: boolean;
};
export type OpportunityReport = {
  scope_label: string;
  period_start: string | null;
  period_end: string | null;
  last_transaction_date: string | null;
  currency: string;
  total_yearly: string;
  opportunities: Opportunity[];
  dismissed_count: number;
  method: string[];
};

export const fetchOpportunities = (scope: AccountScope = "", fetchImpl: FetchImpl = fetch) =>
  getJson<OpportunityReport>(`/savings/opportunities${query(scopeParams(scope))}`, fetchImpl, API_URL);
export const dismissOpportunity = (key: string) =>
  sendJson<{ updated: number }>("POST", "/savings/opportunities/dismiss", { key });
export const restoreOpportunity = (key: string) =>
  sendJson<{ updated: number }>("POST", "/savings/opportunities/restore", { key });

// --- Cashflowvoorspelling (Sprint 7) --------------------------------------------------------
export type ForecastHorizon = 30 | 60 | 90;

export type ForecastPoint = { date: string; balance: string };

export type ForecastEvent = {
  date: string;
  account_id: number;
  account_label: string;
  name: string;
  amount: string;
  currency: string;
  frequency: Frequency;
};

export type AccountForecast = {
  account_id: number;
  label: string;
  kind: AccountKind;
  currency: string;
  start_date: string;
  start_balance: string;
  expected_income: string;
  expected_fixed: string;
  expected_variable: string;
  variable_per_month: string;
  end_balance: string;
  lowest_balance: string;
  lowest_date: string;
  threshold: string;
  threshold_is_default: boolean;
  below_threshold_date: string | null;
};

export type ForecastWarning = {
  account_id: number;
  account_label: string;
  date: string;
  balance: string;
  threshold: string;
  currency: string;
};

export type ForecastReport = {
  scope_label: string;
  currency: string;
  horizon_days: ForecastHorizon;
  start_date: string | null;
  end_date: string | null;
  start_balance: string;
  end_balance: string;
  lowest_balance: string;
  lowest_date: string | null;
  expected_income: string;
  expected_fixed: string;
  expected_variable: string;
  is_stale: boolean;
  points: ForecastPoint[];
  accounts: AccountForecast[];
  events: ForecastEvent[];
  warnings: ForecastWarning[];
  skipped: { label: string; reason: string }[];
  method: string[];
};

export const fetchForecast = (
  days: ForecastHorizon = 90,
  scope: AccountScope = "",
  fetchImpl: FetchImpl = fetch,
) => getJson<ForecastReport>(`/forecast/cashflow${query({ days, ...scopeParams(scope) })}`, fetchImpl, API_URL);

// --- Gegevensbeheer (Sprint 8) ---------------------------------------------------------------
export type DeleteResult = { transactions: number; accounts: number; imports: number };

export const WIPE_CONFIRM_TEXT = "ALLES WISSEN";

export const undoImport = (id: number) => sendJson<DeleteResult>("POST", `/data/imports/${id}/undo`);
export const deleteAccount = (id: number, password: string) =>
  sendJson<DeleteResult>("POST", `/data/accounts/${id}/delete`, { password });
export const wipeBankData = (password: string) =>
  sendJson<DeleteResult>("POST", "/data/wipe", { password, confirm: WIPE_CONFIRM_TEXT });

/** Downloadlink voor de CSV-export (de browser volgt hem met de sessiecookie). */
export const exportUrl = (filters: { scope?: AccountScope; date_from?: string; date_to?: string } = {}) =>
  `${API_URL}/data/export/transactions${query({
    ...scopeParams(filters.scope ?? ""),
    date_from: filters.date_from,
    date_to: filters.date_to,
  })}`;

// --- Gezin (Sprint 8) ------------------------------------------------------------------------
export type SplitMode = "equal" | "fixed" | "income";

export const SPLIT_MODE_LABELS: Record<SplitMode, string> = {
  equal: "Gelijk verdeeld",
  fixed: "Afgesproken percentages",
  income: "Naar inkomen",
};

export type MemberIban = { id: number; iban_masked: string };

export type HouseholdMember = {
  id: number;
  name: string;
  /** Afgesproken aandeel in procent (decimale string), enkel gebruikt bij "fixed". */
  split_percent: string | null;
  account_ids: number[];
  ibans: MemberIban[];
};

export type Household = { split_mode: SplitMode; members: HouseholdMember[] };

export type GroupSummary = {
  key: string;
  label: string;
  member_id: number | null;
  account_count: number;
  income: string;
  expenses: string;
  net: string;
  top_categories: { name: string; amount: string }[];
};

export type HouseholdOverview = {
  month: string | null;
  currency: string;
  groups: GroupSummary[];
  total: GroupSummary | null;
  member_count: number;
  method: string[];
};

export type CategoryTrend = {
  name: string;
  monthly: string[];
  total: string;
  average: string;
  by_group: Record<string, string>;
};

export type HouseholdCategories = {
  months: string[];
  currency: string;
  groups: { key: string; label: string }[];
  categories: CategoryTrend[];
  monthly_totals: string[];
  total: string;
};

export type MemberShare = {
  member_id: number;
  name: string;
  share_percent: string;
  contributed: string;
  expected: string;
  difference: string;
};

export type SplitMonth = {
  month: string;
  joint_expenses: string;
  other_deposits: string;
  mode_used: SplitMode;
  members: MemberShare[];
};

export type SplitReport = {
  mode: SplitMode;
  mode_label: string;
  currency: string;
  joint_account_count: number;
  months: SplitMonth[];
  totals: MemberShare[];
  joint_expenses: string;
  notes: string[];
  method: string[];
};

export const fetchHousehold = (fetchImpl: FetchImpl = fetch) =>
  getJson<Household>("/household", fetchImpl, API_URL);
export const fetchHouseholdOverview = (month?: string, fetchImpl: FetchImpl = fetch) =>
  getJson<HouseholdOverview>(`/household/overview${query({ month })}`, fetchImpl, API_URL);
export const fetchHouseholdCategories = (months = 12, month?: string, fetchImpl: FetchImpl = fetch) =>
  getJson<HouseholdCategories>(`/household/categories${query({ month, months })}`, fetchImpl, API_URL);
export const fetchHouseholdSplit = (months = 12, month?: string, fetchImpl: FetchImpl = fetch) =>
  getJson<SplitReport>(`/household/split${query({ month, months })}`, fetchImpl, API_URL);
export const setSplitMode = (split_mode: SplitMode) =>
  sendJson<Household>("PATCH", "/household/settings", { split_mode });
export const createMember = (m: { name: string; split_percent?: string | null }) =>
  sendJson<Household>("POST", "/household/members", m);
export const updateMember = (id: number, m: { name?: string; split_percent?: string | null }) =>
  sendJson<Household>("PATCH", `/household/members/${id}`, m);
export const deleteMember = (id: number) => sendJson<Household>("DELETE", `/household/members/${id}`);
export const addMemberIban = (id: number, iban: string) =>
  sendJson<Household>("POST", `/household/members/${id}/ibans`, { iban });
export const removeMemberIban = (id: number, ibanId: number) =>
  sendJson<Household>("DELETE", `/household/members/${id}/ibans/${ibanId}`);
