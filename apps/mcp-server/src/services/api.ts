/**
 * Client voor de read-only MCP-endpoints van de FinanceOS-backend.
 *
 * - Enkel GET, enkel naar een vaste lijst paden (geen generieke proxy).
 * - Het API-token gaat enkel in de Authorization-header naar de geconfigureerde backend.
 * - Foutmeldingen bevatten nooit het token.
 */
import type { Config } from "../config.js";

export const ALLOWED_PATHS = [
  "/mcp/balances",
  "/mcp/transactions",
  "/mcp/summary/monthly",
  "/mcp/spending/categories",
  "/mcp/recurring",
  "/mcp/budgets",
  "/mcp/savings",
  "/mcp/insights",
  "/mcp/report/monthly",
  "/mcp/savings-opportunities",
  "/mcp/cashflow-forecast",
  "/mcp/household",
] as const;

export type AllowedPath = (typeof ALLOWED_PATHS)[number];
export type QueryValue = string | number | undefined;

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null,
  ) {
    super(message);
  }
}

export class FinanceOsApi {
  constructor(
    private readonly config: Config,
    private readonly fetchImpl: typeof fetch = fetch,
  ) {}

  async get(path: AllowedPath, params: Record<string, QueryValue> = {}): Promise<unknown> {
    if (!(ALLOWED_PATHS as readonly string[]).includes(path)) {
      throw new ApiError("Pad niet toegestaan.", null);
    }
    const url = new URL(this.config.apiUrl + path);
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== "") url.searchParams.set(key, String(value));
    }
    let res: Response;
    try {
      res = await this.fetchImpl(url, {
        method: "GET",
        headers: { Authorization: `Bearer ${this.config.apiToken}`, Accept: "application/json" },
        redirect: "error",
        signal: AbortSignal.timeout(this.config.timeoutMs),
      });
    } catch {
      throw new ApiError(
        "FinanceOS-backend niet bereikbaar. Draait Docker (docker compose up -d)?",
        null,
      );
    }
    if (!res.ok) throw new ApiError(await describe(res), res.status);
    return res.json();
  }
}

async function describe(res: Response): Promise<string> {
  if (res.status === 401) {
    return "API-token geweigerd (ongeldig of ingetrokken). Maak een nieuw token aan met create-token.";
  }
  try {
    const body = (await res.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return `${body.detail} (HTTP ${res.status})`;
  } catch {
    // geen JSON
  }
  return `FinanceOS-backend gaf een fout (HTTP ${res.status}).`;
}
