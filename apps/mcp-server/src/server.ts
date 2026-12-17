import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";

import { ApiError, type FinanceOsApi } from "./services/api.js";
import { TOOLS } from "./tools/definitions.js";

export const SERVER_INSTRUCTIONS =
  "FinanceOS geeft read-only toegang tot gecontroleerde financiële gegevens uit geïmporteerde " +
  "KBC-exports. Alle bedragen en totalen zijn exact berekend door FinanceOS: neem ze letterlijk " +
  "over en reken niet zelf. Het zijn laatst geïmporteerde gegevens, geen live saldi; vermeld de " +
  "periode en de datum van de laatste import. Er zijn geen tools om betalingen, overschrijvingen " +
  "of wijzigingen uit te voeren. Vraag liever aggregaten dan losse verrichtingen.";

export function createServer(api: FinanceOsApi, version = "0.1.0"): McpServer {
  const server = new McpServer(
    { name: "financeos", version },
    { instructions: SERVER_INSTRUCTIONS },
  );

  for (const tool of TOOLS) {
    server.registerTool(
      tool.name,
      {
        title: tool.title,
        description: tool.description,
        inputSchema: tool.input,
        annotations: {
          title: tool.title,
          readOnlyHint: true,
          destructiveHint: false,
          idempotentHint: true,
          openWorldHint: false,
        },
      },
      async (args: Record<string, unknown>) => {
        try {
          const data = await api.get(tool.path, tool.params(args ?? {}));
          return { content: [{ type: "text" as const, text: JSON.stringify(data, null, 2) }] };
        } catch (err) {
          const message = err instanceof ApiError ? err.message : "Onverwachte fout in de MCP-server.";
          return { isError: true, content: [{ type: "text" as const, text: message }] };
        }
      },
    );
  }

  server.registerPrompt(
    "maandrapport",
    {
      title: "Maandrapport",
      description: "Schrijf een maandrapport op basis van de gecontroleerde FinanceOS-cijfers.",
      argsSchema: {
        month: z.string().regex(/^\d{4}-(0[1-9]|1[0-2])$/).optional().describe("Maand als JJJJ-MM"),
      },
    },
    ({ month }) => ({
      messages: [
        {
          role: "user" as const,
          content: {
            type: "text" as const,
            text:
              `Roep generate_monthly_report aan${month ? ` met month="${month}"` : ""} en schrijf ` +
              "een beknopt maandrapport in het Nederlands: resultaat (inkomsten, uitgaven, netto, " +
              "vergelijking met vorige maand), grootste uitgavencategorieën, budgetten, opvallende " +
              "wijzigingen en spaardoelen. Gebruik uitsluitend de cijfers uit de tool, reken niets " +
              "zelf uit, vermeld de periode en de laatste import, en geef geen beleggingsadvies.",
          },
        },
      ],
    }),
  );

  return server;
}
