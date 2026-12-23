// Money is always an integer in minor units (cents, paise). These lists match
// app/utils/money.py: Stripe's rules, which differ from Intl for a few codes.
const ZERO_DECIMAL = new Set(
  "bif clp djf gnf jpy kmf krw mga pyg rwf ugx vnd vuv xaf xof xpf".split(" ")
);
const THREE_DECIMAL = new Set("bhd jod kwd omr tnd".split(" "));

export function decimalsFor(currency) {
  const c = currency.toLowerCase();
  if (ZERO_DECIMAL.has(c)) return 0;
  return THREE_DECIMAL.has(c) ? 3 : 2;
}

function format(minor, currency, options) {
  const major = minor / 10 ** decimalsFor(currency);
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency,
      currencyDisplay: "narrowSymbol",
      ...options,
    }).format(major);
  } catch {
    return `${major} ${currency.toUpperCase()}`; // a code Intl doesn't accept
  }
}

export function formatMoney(minor, currency) {
  const digits = decimalsFor(currency);
  return format(minor, currency, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export const formatCompact = (minor, currency) =>
  format(minor, currency, {
    notation: "compact",
    minimumFractionDigits: 0,
    maximumFractionDigits: 1,
  });

// "19.99" -> 1999 without going through a float. Returns null if invalid.
export function parseMoney(text, currency) {
  const digits = decimalsFor(currency);
  const match = /^(\d+)(?:\.(\d*))?$/.exec(text.trim().replace(/,/g, ""));
  if (!match) return null;
  const fraction = match[2] ?? "";
  if (fraction.length > digits) return null;
  const minor = Number(match[1] + fraction.padEnd(digits, "0"));
  return Number.isSafeInteger(minor) && minor > 0 ? minor : null;
}

export const toMajorText = (minor, currency) =>
  (minor / 10 ** decimalsFor(currency)).toFixed(decimalsFor(currency));

export const formatDate = (iso) =>
  new Date(iso).toLocaleDateString(undefined, { dateStyle: "medium" });

export const formatDateTime = (iso) =>
  new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

export const shortId = (id) => id.slice(0, 8);
