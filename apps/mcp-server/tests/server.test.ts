import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { describe, expect, it, vi } from "vitest";

import { createServer } from "../src/server.js";
import { ALLOWED_PATHS, FinanceOsApi } from "../src/services/api.js";
import { TOOLS } from "../src/tools/definitions.js";

const TOKEN = "fos_abcdefghijklmnopqrstuvwxyz012345";
const CONFIG = { apiUrl: "http://127.0.0.1:8000", apiToken: TOKEN, timeoutMs: 1000 };

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

async function connect(fetchImpl: unknown) {
  const server = createServer(new FinanceOsApi(CONFIG, fetchImpl as typeof fetch));
  const client = new Client({ name: "test", version: "0" });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await Promise.all([server.connect(a), client.connect(b)]);
  return client;
}

const text = (result: unknown) =>
  ((result as { content: { type: string; text: string }[] }).content[0] ?? { text: "" }).text;

describe("toolset", () => {
  it("bevat exact de read-only allowlist uit het ontwerp", async () => {
    const client = await connect(vi.fn());
    const { tools } = await client.listTools();
    expect(tools.map((t) => t.name).sort()).toEqual(
      [
        "generate_monthly_report",
        "get_balances",
        "get_budget_status",
        "get_financial_insights",
        "get_monthly_summary",
        "get_recurring_payments",
        "get_savings_opportunities",
        "get_cashflow_forecast",
        "get_household_summary",
        "get_savings_progress",
        "get_spending_by_category",
        "get_transactions",
      ].sort(),
    );
    for (const tool of tools) {
      expect(tool.annotations).toMatchObject({ readOnlyHint: true, destructiveHint: false });
      expect(tool.name).toMatch(/^(get|generate)_/);
      expect(tool.name).not.toMatch(/sql|proxy|write|transfer|execute/i);
    }
    expect(new Set(TOOLS.map((t) => t.path)).size).toBe(TOOLS.length);
    for (const t of TOOLS) expect(ALLOWED_PATHS).toContain(t.path);
  });

  it("roept het vaste pad aan met GET, token en gevalideerde parameters", async () => {
    const fetchMock = vi.fn(() => Promise.resolve(json(200, { month: "2026-12", income: "2650.00" })));
    const client = await connect(fetchMock);
    const result = await client.callTool({
      name: "get_transactions",
      arguments: { category: "Boodschappen", limit: 10, order: "amount" },
    });
    expect(result.isError).toBeFalsy();
    const [url, init] = fetchMock.mock.calls[0] as unknown as [URL, RequestInit];
    expect(url.toString()).toBe(
      "http://127.0.0.1:8000/mcp/transactions?category=Boodschappen&order=amount&limit=10",
    );
    expect(init.method).toBe("GET");
    expect((init.headers as Record<string, string>).Authorization).toBe(`Bearer ${TOKEN}`);

    const report = await client.callTool({ name: "generate_monthly_report", arguments: { month: "2026-12" } });
    expect(String((fetchMock.mock.calls[1] as unknown as [URL])[0])).toBe(
      "http://127.0.0.1:8000/mcp/report/monthly?month=2026-12",
    );
    expect(JSON.parse(text(report))).toEqual({ month: "2026-12", income: "2650.00" });
  });

  it("weigert ongeldige invoer zonder de backend aan te roepen", async () => {
    const fetchMock = vi.fn();
    const client = await connect(fetchMock);
    for (const args of [{ month: "12-2026" }, { month: "2026-13" }]) {
      const r = await client.callTool({ name: "get_monthly_summary", arguments: args });
      expect(r.isError).toBe(true);
    }
    const tooMany = await client.callTool({ name: "get_transactions", arguments: { limit: 500 } });
    expect(tooMany.isError).toBe(true);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("cashflowvoorspelling: enkel 30, 60 of 90 dagen", async () => {
    const fetchMock = vi.fn(() => Promise.resolve(json(200, { end_balance: "7282.01" })));
    const client = await connect(fetchMock);
    const ok = await client.callTool({ name: "get_cashflow_forecast", arguments: { days: 30 } });
    expect(ok.isError).toBeFalsy();
    expect(String((fetchMock.mock.calls[0] as unknown as [URL])[0])).toBe(
      "http://127.0.0.1:8000/mcp/cashflow-forecast?days=30",
    );
    const bad = await client.callTool({ name: "get_cashflow_forecast", arguments: { days: 45 } });
    expect(bad.isError).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("gezinsanalyse: maand en 1 tot 24 maanden", async () => {
    const fetchMock = vi.fn(() => Promise.resolve(json(200, { joint_expenses: "2800.00" })));
    const client = await connect(fetchMock);
    const ok = await client.callTool({
      name: "get_household_summary",
      arguments: { month: "2026-11", months: 6 },
    });
    expect(ok.isError).toBeFalsy();
    expect(String((fetchMock.mock.calls[0] as unknown as [URL])[0])).toBe(
      "http://127.0.0.1:8000/mcp/household?month=2026-11&months=6",
    );
    const bad = await client.callTool({ name: "get_household_summary", arguments: { months: 25 } });
    expect(bad.isError).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("geeft nette foutmeldingen zonder token", async () => {
    const cases: [ReturnType<typeof vi.fn>, RegExp][] = [
      [vi.fn().mockResolvedValue(json(401, { detail: "x" })), /token geweigerd/],
      [vi.fn().mockResolvedValue(json(422, { detail: "Onbekende categorie." })), /Onbekende categorie\. \(HTTP 422\)/],
      [vi.fn().mockRejectedValue(new TypeError(`fetch failed ${TOKEN}`)), /niet bereikbaar/],
    ];
    for (const [fetchMock, expected] of cases) {
      const client = await connect(fetchMock);
      const r = await client.callTool({ name: "get_balances", arguments: {} });
      expect(r.isError).toBe(true);
      expect(text(r)).toMatch(expected);
      expect(text(r)).not.toContain(TOKEN);
    }
  });

  it("biedt een maandrapport-prompt aan", async () => {
    const client = await connect(vi.fn());
    const { prompts } = await client.listPrompts();
    expect(prompts.map((p) => p.name)).toEqual(["maandrapport"]);
    const p = await client.getPrompt({ name: "maandrapport", arguments: { month: "2026-11" } });
    const msg = p.messages[0]?.content as { text: string };
    expect(msg.text).toContain('generate_monthly_report aan met month="2026-11"');
    expect(msg.text).toContain("reken niets");
  });
});

describe("FinanceOsApi", () => {
  it("weigert paden buiten de allowlist", async () => {
    const api = new FinanceOsApi(CONFIG, vi.fn());
    await expect(api.get("/accounts" as never)).rejects.toThrow("Pad niet toegestaan");
  });
});
