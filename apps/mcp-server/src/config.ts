/**
 * Configuratie uit environment variables. Het token komt uit FINANCEOS_API_TOKEN of uit een
 * bestand (FINANCEOS_API_TOKEN_FILE, standaard ~/.financeos/mcp-token, rechten 600) en wordt
 * nooit gelogd of teruggegeven. De backend-URL komt uit FINANCEOS_API_URL, anders uit
 * ~/.financeos/api-url (FINANCEOS_API_URL_FILE; geschreven door mcp-setup.sh --remote), anders
 * de lokale backend.
 */
import { readFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

export type Config = { apiUrl: string; apiToken: string; timeoutMs: number };

const LOCAL_HOSTS = new Set(["127.0.0.1", "localhost", "[::1]", "::1"]);

export class ConfigError extends Error {}

export const DEFAULT_TOKEN_FILE = join(homedir(), ".financeos", "mcp-token");
export const DEFAULT_URL_FILE = join(homedir(), ".financeos", "api-url");
const LOCAL_URL = "http://127.0.0.1:8000";

function readApiUrl(env: NodeJS.ProcessEnv): string {
  if (env.FINANCEOS_API_URL?.trim()) return env.FINANCEOS_API_URL.trim();
  try {
    return readFileSync(env.FINANCEOS_API_URL_FILE || DEFAULT_URL_FILE, "utf8").trim() || LOCAL_URL;
  } catch {
    return LOCAL_URL;
  }
}

function readToken(env: NodeJS.ProcessEnv): string {
  if (env.FINANCEOS_API_TOKEN) return env.FINANCEOS_API_TOKEN.trim();
  const file = env.FINANCEOS_API_TOKEN_FILE || DEFAULT_TOKEN_FILE;
  let mode: number;
  try {
    mode = statSync(file).mode;
  } catch {
    return "";
  }
  if (process.platform !== "win32" && (mode & 0o077) !== 0) {
    throw new ConfigError(`Tokenbestand ${file} is leesbaar voor anderen; zet de rechten op 600 (chmod 600).`);
  }
  return readFileSync(file, "utf8").trim();
}

export function loadConfig(env: NodeJS.ProcessEnv = process.env): Config {
  const rawUrl = readApiUrl(env);
  let url: URL;
  try {
    url = new URL(rawUrl);
  } catch {
    throw new ConfigError("FINANCEOS_API_URL is geen geldige URL.");
  }
  if (url.protocol !== "https:" && !(url.protocol === "http:" && LOCAL_HOSTS.has(url.hostname))) {
    // Het token mag nooit onversleuteld over een netwerk gaan.
    throw new ConfigError("FINANCEOS_API_URL moet https gebruiken of naar 127.0.0.1/localhost wijzen.");
  }
  const apiToken = readToken(env);
  if (!/^fos_[A-Za-z0-9_-]{20,}$/.test(apiToken)) {
    throw new ConfigError(
      "Geen geldig API-token (FINANCEOS_API_TOKEN of ~/.financeos/mcp-token). " +
        "Maak er een aan met ./scripts/mcp-setup.sh.",
    );
  }
  const timeoutMs = Number.parseInt(env.FINANCEOS_API_TIMEOUT_MS ?? "15000", 10);
  return {
    apiUrl: url.toString().replace(/\/+$/, ""),
    apiToken,
    timeoutMs: Number.isFinite(timeoutMs) && timeoutMs > 0 ? timeoutMs : 15000,
  };
}
