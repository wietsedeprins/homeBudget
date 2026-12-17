/**
 * Allowlist van read-only tools. Elke tool roept exact één vast backend-pad aan met
 * gevalideerde parameters. Er bestaan geen schrijf-, betaal- of generieke tools.
 */
import { z } from "zod";

import type { AllowedPath, QueryValue } from "../services/api.js";

const month = z
  .string()
  .regex(/^\d{4}-(0[1-9]|1[0-2])$/, "Gebruik JJJJ-MM, bv. 2026-12")
  .describe("Maand als JJJJ-MM. Weglaten = maand van de laatste geïmporteerde verrichting.");
const isoDate = z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Gebruik JJJJ-MM-DD");

export type ToolDefinition = {
  name: string;
  title: string;
  description: string;
  path: AllowedPath;
  input: z.ZodRawShape;
  /** Zet de gevalideerde invoer om naar queryparameters. */
  params: (args: Record<string, unknown>) => Record<string, QueryValue>;
};

const pick =
  (...keys: string[]) =>
  (args: Record<string, unknown>): Record<string, QueryValue> =>
    Object.fromEntries(
      keys.map((k) => [k, args[k] === undefined ? undefined : (args[k] as string | number)]),
    );

const COMMON =
  " Gegevens zijn de laatst geïmporteerde KBC-gegevens (geen live saldo); vermeld de periode " +
  "en de datum van de laatste import uit `meta`. Neem bedragen letterlijk over en reken ze niet zelf uit.";

export const TOOLS: ToolDefinition[] = [
  {
    name: "get_balances",
    title: "Saldi",
    description: "Laatst bekende geïmporteerde saldi per rekening (gemaskeerd nummer) en het totaal." + COMMON,
    path: "/mcp/balances",
    input: {},
    params: () => ({}),
  },
  {
    name: "get_transactions",
    title: "Verrichtingen",
    description:
      "Verrichtingen binnen een periode of filter, met aantal en totalen van alle gevonden " +
      "verrichtingen. Maximaal 100 per vraag; zonder tegenrekeningen of vrije mededelingen. " +
      "Gebruik liever get_monthly_summary of get_spending_by_category voor totalen." +
      COMMON,
    path: "/mcp/transactions",
    input: {
      date_from: isoDate.optional().describe("Vanaf (JJJJ-MM-DD). Standaard 30 dagen voor date_to."),
      date_to: isoDate.optional().describe("Tot en met (JJJJ-MM-DD). Standaard de laatste verrichting."),
      category: z
        .string()
        .max(60)
        .optional()
        .describe('Categorienaam, bv. "Boodschappen", of "Zonder categorie".'),
      q: z.string().min(2).max(60).optional().describe("Zoekterm in omschrijving of tegenpartij."),
      direction: z.enum(["in", "out"]).optional().describe("in = inkomsten, out = uitgaven."),
      order: z.enum(["date", "amount"]).optional().describe("Sorteer op datum (standaard) of grootste bedrag."),
      limit: z.number().int().min(1).max(100).optional().describe("Aantal (standaard 25, max 100)."),
    },
    params: pick("date_from", "date_to", "category", "q", "direction", "order", "limit"),
  },
  {
    name: "get_monthly_summary",
    title: "Maandoverzicht",
    description:
      "Inkomsten, uitgaven en nettoresultaat van een maand, met de vorige maand en per categorie. " +
      "Interne overschrijvingen tellen niet mee." +
      COMMON,
    path: "/mcp/summary/monthly",
    input: { month: month.optional() },
    params: pick("month"),
  },
  {
    name: "get_spending_by_category",
    title: "Uitgaven per categorie",
    description:
      "Uitgaven per categorie over 1 tot 12 maanden (t.e.m. `month`), met aandeel en maandgemiddelde." +
      COMMON,
    path: "/mcp/spending/categories",
    input: {
      month: month.optional(),
      months: z.number().int().min(1).max(12).optional().describe("Aantal maanden (standaard 1)."),
    },
    params: pick("month", "months"),
  },
  {
    name: "get_recurring_payments",
    title: "Terugkerende betalingen",
    description:
      "Vermoedelijke vaste betalingen en inkomsten (abonnementen, huur, loon) met frequentie, " +
      "prijswijzigingen en geschatte maandlast." +
      COMMON,
    path: "/mcp/recurring",
    input: {},
    params: () => ({}),
  },
  {
    name: "get_budget_status",
    title: "Budgetten",
    description: "Budgetten en benutting voor een maand (besteed, resterend, status ok/warning/over)." + COMMON,
    path: "/mcp/budgets",
    input: { month: month.optional() },
    params: pick("month"),
  },
  {
    name: "get_savings_progress",
    title: "Spaardoelen",
    description: "Voortgang van spaardoelen en het benodigde bedrag per maand tot de doeldatum." + COMMON,
    path: "/mcp/savings",
    input: {},
    params: () => ({}),
  },
  {
    name: "get_financial_insights",
    title: "Inzichten",
    description:
      "Vooraf berekende inzichten voor een maand: opvallende wijzigingen per categorie, budgetten, " +
      "prijswijzigingen, negatief resultaat, verrichtingen zonder categorie." +
      COMMON,
    path: "/mcp/insights",
    input: { month: month.optional() },
    params: pick("month"),
  },
  {
    name: "generate_monthly_report",
    title: "Maandrapport",
    description:
      "Alle gecontroleerde cijfers voor een maandrapport (overzicht, topcategorieën, budgetten, " +
      "prijswijzigingen, spaardoelen, inzichten, datakwaliteit) plus schrijfinstructies. " +
      "Schrijf het rapport uitsluitend op basis van deze cijfers." +
      COMMON,
    path: "/mcp/report/monthly",
    input: { month: month.optional() },
    params: pick("month"),
  },
  {
    name: "get_savings_opportunities",
    title: "Besparingskansen",
    description:
      "Berekende besparingskansen over de laatste 12 volledige maanden: dubbele of overlappende " +
      "abonnementen, prijsstijgingen, categorieën boven je eigen gemiddelde en bankkosten. Elke " +
      "kans heeft een besparing per maand/jaar, een zekerheid (confidence) en de onderbouwing in " +
      "cijfers (evidence). Verzin geen andere besparingen of bedragen; verborgen rekeningen en " +
      "door de gebruiker verborgen kansen zitten er niet in." +
      COMMON,
    path: "/mcp/savings-opportunities",
    input: {},
    params: () => ({}),
  },
  {
    name: "get_cashflow_forecast",
    title: "Cashflowvoorspelling",
    description:
      "Verwacht saldo van de zichtbare rekeningen voor de komende 30, 60 of 90 dagen, vanaf het " +
      "laatst geïmporteerde saldo: verwachte inkomsten, vaste en variabele uitgaven, het laagste " +
      "punt, waarschuwingen per rekening en de eerstvolgende verwachte bedragen. Het is een " +
      "prognose, geen zekerheid; vermeld het vertrekpunt (start_date)." +
      COMMON,
    path: "/mcp/cashflow-forecast",
    input: {
      days: z
        .union([z.literal(30), z.literal(60), z.literal(90)])
        .optional()
        .describe("Horizon in dagen: 30, 60 of 90 (standaard 90)."),
    },
    params: pick("days"),
  },
  {
    name: "get_household_summary",
    title: "Gezinsanalyse",
    description:
      "Gezinsanalyse: inkomsten en uitgaven per gezinslid en voor de gezamenlijke rekening(en), " +
      "de verdeling van de gezamenlijke kosten (bijdrage, verwacht aandeel en verschil per " +
      "gezinslid) en de grootste gezinskosten per categorie over 1 tot 24 maanden (t.e.m. `month`)." +
      COMMON,
    path: "/mcp/household",
    input: {
      month: month.optional(),
      months: z.number().int().min(1).max(24).optional().describe("Aantal maanden (standaard 12)."),
    },
    params: pick("month", "months"),
  },
];
