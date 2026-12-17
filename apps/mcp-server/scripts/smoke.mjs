#!/usr/bin/env node
/**
 * Rooktest: start de gebouwde MCP-server (dist/index.js) zoals Claude dat doet, roept elke
 * tool één keer aan en toont per tool of het lukte. Gebruikt dezelfde configuratie als de
 * server (FINANCEOS_API_URL, token uit FINANCEOS_API_TOKEN of ~/.financeos/mcp-token).
 *
 *   npm run build && npm run smoke            # leesbaar overzicht
 *   node scripts/smoke.mjs --json             # machineleesbaar (integratietests)
 *
 * Toont geen bedragen of verrichtingen, enkel tool-namen en of ze slaagden.
 */
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const asJson = process.argv.includes("--json");

const transport = new StdioClientTransport({
  command: process.execPath,
  args: [join(root, "dist", "index.js")],
  env: { ...process.env },
  stderr: "pipe",
});
const client = new Client({ name: "financeos-smoke", version: "1.0.0" });
await client.connect(transport);

const { tools } = await client.listTools();
const results = [];
for (const tool of tools) {
  const r = await client.callTool({ name: tool.name, arguments: {} });
  const text = r.content?.[0]?.type === "text" ? r.content[0].text : "";
  let meta = null;
  try {
    meta = JSON.parse(text).meta ?? null;
  } catch {
    // foutmelding als tekst
  }
  results.push({
    tool: tool.name,
    ok: !r.isError,
    readOnly: tool.annotations?.readOnlyHint === true,
    hasMeta: meta !== null,
    error: r.isError ? text.slice(0, 200) : undefined,
  });
}
const prompts = (await client.listPrompts()).prompts.map((p) => p.name);
await client.close();

if (asJson) {
  console.log(JSON.stringify({ tools: results, prompts }));
} else {
  for (const r of results) console.log(`${r.ok ? "OK  " : "FOUT"} ${r.tool}${r.error ? ` – ${r.error}` : ""}`);
  console.log(`Prompts: ${prompts.join(", ")}`);
}
process.exitCode = results.every((r) => r.ok) ? 0 : 1;
