#!/usr/bin/env node
/**
 * FinanceOS MCP-server (stdio). Start via Claude Code/Desktop met FINANCEOS_API_URL en
 * FINANCEOS_API_TOKEN in de omgeving. Schrijft nooit naar stdout behalve het MCP-protocol.
 */
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";

import { ConfigError, loadConfig } from "./config.js";
import { createServer } from "./server.js";
import { FinanceOsApi } from "./services/api.js";

async function main(): Promise<void> {
  const config = loadConfig();
  const server = createServer(new FinanceOsApi(config));
  await server.connect(new StdioServerTransport());
  console.error(`FinanceOS MCP-server actief (backend ${config.apiUrl}).`);
}

main().catch((err: unknown) => {
  console.error(err instanceof ConfigError ? err.message : "MCP-server kon niet starten.");
  process.exit(1);
});
