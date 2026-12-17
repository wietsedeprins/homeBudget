/**
 * Geldbedragen zonder floating-point. De API levert bedragen als decimale strings ("-123.45");
 * we rekenen in centen met BigInt en formatteren zelf in nl-BE-notatie.
 */

const DECIMAL = /^(-|\+)?(\d+)(?:\.(\d{1,2}))?$/;

export function toCents(value: string): bigint {
  const match = DECIMAL.exec(value.trim());
  if (!match) throw new Error(`Ongeldig bedrag: ${value}`);
  const [, sign, whole, fraction = ""] = match;
  const cents = BigInt(whole) * 100n + BigInt(fraction.padEnd(2, "0"));
  return sign === "-" ? -cents : cents;
}

export function sumAmounts(values: string[]): bigint {
  return values.reduce((total, v) => total + toCents(v), 0n);
}

const CURRENCY_SYMBOLS: Record<string, string> = { EUR: "€", USD: "$", GBP: "£" };

export function formatCents(cents: bigint, currency = "EUR"): string {
  const negative = cents < 0n;
  const abs = negative ? -cents : cents;
  const whole = (abs / 100n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const fraction = (abs % 100n).toString().padStart(2, "0");
  const symbol = CURRENCY_SYMBOLS[currency] ?? currency;
  return `${negative ? "-" : ""}${symbol} ${whole},${fraction}`;
}

export function formatAmount(value: string, currency = "EUR"): string {
  return formatCents(toCents(value), currency);
}

/** "2026-12-02" -> "02/12/2026" zonder tijdzone-effecten. */
export function formatDate(isoDate: string): string {
  const [y, m, d] = isoDate.slice(0, 10).split("-");
  return `${d}/${m}/${y}`;
}

const MONTHS_NL = [
  "januari", "februari", "maart", "april", "mei", "juni",
  "juli", "augustus", "september", "oktober", "november", "december",
];

/** "2026-12-01" -> "december 2026" */
export function formatMonth(isoDate: string): string {
  const [y, m] = isoDate.slice(0, 7).split("-");
  return `${MONTHS_NL[Number(m) - 1]} ${y}`;
}

/**
 * Enkel voor grafiekafmetingen (Recharts heeft getallen nodig). Nooit gebruiken om mee te
 * rekenen of om bedragen te tonen: labels en tooltips gebruiken altijd de originele string.
 */
export function toChartValue(value: string): number {
  const cents = toCents(value);
  return Number(cents) / 100;
}

/** "80.5" -> "80,5 %" */
export function formatPercent(value: string): string {
  const [whole, fraction] = value.split(".");
  const trimmed = fraction?.replace(/0+$/, "");
  return `${whole}${trimmed ? `,${trimmed}` : ""} %`;
}

/** "2026-12-01" of "2026-12" -> "2026-12" */
export function monthKey(isoDate: string): string {
  return isoDate.slice(0, 7);
}

/** Verschuift "2026-12" met n maanden. */
export function shiftMonth(month: string, n: number): string {
  const [y, m] = month.split("-").map((part) => Number.parseInt(part, 10));
  const index = y * 12 + (m - 1) + n;
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}`;
}

const MONTHS_SHORT = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"];

/** "2026-12-01" -> "dec '26" (grafiekas) */
export function formatMonthShort(isoDate: string): string {
  const [y, m] = isoDate.slice(0, 7).split("-");
  return `${MONTHS_SHORT[Number.parseInt(m, 10) - 1]} '${y.slice(2)}`;
}

/** Valideert invoer zoals "12,50", "1.234,56" of "12.5" en geeft "12.50" terug (of null). */
export function parseAmountInput(input: string): string | null {
  let text = input.trim().replace(/\s|€/g, "");
  if (text.includes(",")) text = text.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(text)) text = text.replace(/\./g, ""); // "2.500" = 2500
  if (!/^\d+(\.\d{1,2})?$/.test(text)) return null;
  const [whole, fraction = ""] = text.split(".");
  return `${BigInt(whole).toString()}.${fraction.padEnd(2, "0")}`;
}

const DATE_TIME = new Intl.DateTimeFormat("nl-BE", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Europe/Brussels",
});

/** ISO-tijdstip -> "17/12/2026 14:05" (Belgische tijd). */
export function formatDateTime(iso: string): string {
  const parts = Object.fromEntries(DATE_TIME.formatToParts(new Date(iso)).map((p) => [p.type, p.value]));
  return `${parts.day}/${parts.month}/${parts.year} ${parts.hour}:${parts.minute}`;
}

/** Bestandsgrootte: 1536 -> "1,5 kB". */
export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["kB", "MB", "GB"];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(1).replace(".", ",")} ${units[unit]}`;
}
