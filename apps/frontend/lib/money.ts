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
