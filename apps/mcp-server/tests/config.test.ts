import { chmodSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { ConfigError, loadConfig } from "../src/config.js";

const TOKEN = "fos_abcdefghijklmnopqrstuvwxyz012345";

describe("loadConfig", () => {
  it("gebruikt standaard de lokale backend", () => {
    const noFile = join(tmpdir(), "bestaat-niet", "api-url");
    expect(loadConfig({ FINANCEOS_API_TOKEN: TOKEN, FINANCEOS_API_URL_FILE: noFile })).toEqual({
      apiUrl: "http://127.0.0.1:8000",
      apiToken: TOKEN,
      timeoutMs: 15000,
    });
  });

  it("weigert een ontbrekend of ongeldig token, zonder het te tonen", () => {
    const none = join(tmpdir(), "bestaat-niet", "mcp-token");
    expect(() => loadConfig({ FINANCEOS_API_TOKEN_FILE: none })).toThrow(ConfigError);
    expect(() => loadConfig({ FINANCEOS_API_TOKEN: "geheim-maar-fout" })).toThrow(/mcp-setup/);
    try {
      loadConfig({ FINANCEOS_API_TOKEN: "geheim-maar-fout" });
    } catch (err) {
      expect(String(err)).not.toContain("geheim-maar-fout");
    }
  });

  it("leest het token uit een bestand met rechten 600", () => {
    const dir = mkdtempSync(join(tmpdir(), "fos-"));
    const file = join(dir, "mcp-token");
    writeFileSync(file, `${TOKEN}\n`);
    chmodSync(file, 0o600);
    expect(loadConfig({ FINANCEOS_API_TOKEN_FILE: file }).apiToken).toBe(TOKEN);
    chmodSync(file, 0o644);
    expect(() => loadConfig({ FINANCEOS_API_TOKEN_FILE: file })).toThrow(/chmod 600/);
  });

  it("staat onversleuteld http enkel lokaal toe", () => {
    const env = (url: string) => ({ FINANCEOS_API_URL: url, FINANCEOS_API_TOKEN: TOKEN });
    expect(loadConfig(env("http://localhost:8000/")).apiUrl).toBe("http://localhost:8000");
    expect(loadConfig(env("https://financeos.example")).apiUrl).toBe("https://financeos.example");
    expect(() => loadConfig(env("http://192.168.1.10:8000"))).toThrow(ConfigError);
    expect(() => loadConfig(env("geen url"))).toThrow(ConfigError);
  });

  it("leest de server-URL uit een bestand als FINANCEOS_API_URL ontbreekt", () => {
    const dir = mkdtempSync(join(tmpdir(), "fos-"));
    const file = join(dir, "api-url");
    writeFileSync(file, "https://financeos.thuis/api/backend/\n");
    const env = { FINANCEOS_API_TOKEN: TOKEN, FINANCEOS_API_URL_FILE: file };
    expect(loadConfig(env).apiUrl).toBe("https://financeos.thuis/api/backend");
    expect(loadConfig({ ...env, FINANCEOS_API_URL: "http://localhost:8000" }).apiUrl).toBe(
      "http://localhost:8000",
    );
    writeFileSync(file, "http://192.168.1.10:3000/api/backend\n");
    expect(() => loadConfig(env)).toThrow(/https/);
  });
});
