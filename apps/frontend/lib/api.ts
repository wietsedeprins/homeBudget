/** Client voor de FinanceOS-backend (read-only). */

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

export async function fetchBackendState(
  fetchImpl: typeof fetch = fetch,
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
