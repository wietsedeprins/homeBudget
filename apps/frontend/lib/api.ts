/** Client voor de FinanceOS-backend. Enkel lezen, plus het uploaden van exportbestanden. */

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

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

export type Account = {
  id: number;
  name: string | null;
  iban_masked: string;
  currency: string;
  provider: string;
  transaction_count: number;
  /** Decimale string, bv. "2519.55" */
  last_balance: string | null;
  last_balance_date: string | null;
};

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
  if (!res.ok) throw new ApiError(await errorMessage(res), res.status);
  return (await res.json()) as T;
}

async function errorMessage(res: Response): Promise<string> {
  try {
    const body = (await res.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return body.detail;
  } catch {
    // geen JSON
  }
  return `Serverfout (${res.status})`;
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
  if (!res.ok) throw new ApiError(await errorMessage(res), res.status);
  return (await res.json()) as ImportRecord;
}

export function fetchMonthlySummary(fetchImpl: FetchImpl = fetch, baseUrl: string = API_URL) {
  return getJson<MonthlySummary>("/summary/monthly", fetchImpl, baseUrl);
}
