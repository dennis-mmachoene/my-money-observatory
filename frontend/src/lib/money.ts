/** Money arrives from the API as integer cents. These helpers only format; they never do arithmetic on floats. */

const SPACE = "\u00a0"; // non-breaking, so "R1 234" never wraps

function groupThousands(whole: bigint): string {
  return whole.toString().replace(/\B(?=(\d{3})+(?!\d))/g, SPACE);
}

/** -123456 -> "-R1 234.56" (South African style: space for thousands, dot for decimals). */
export function rands(cents: number, opts: { decimals?: boolean } = {}): string {
  const decimals = opts.decimals ?? true;
  const negative = cents < 0;
  let abs = BigInt(Math.abs(Math.round(cents)));
  if (!decimals) abs = (abs + 50n) / 100n * 100n; // round to whole rands
  const whole = abs / 100n;
  const rest = abs % 100n;
  const text = `R${groupThousands(whole)}${decimals ? "." + rest.toString().padStart(2, "0") : ""}`;
  return negative ? `-${text}` : text;
}

/** Whole rands, for headlines and chart labels: "R12 300". */
export function wholeRands(cents: number): string {
  return rands(cents, { decimals: false });
}

/** Compact axis label: R1.2k, R35k, R1.4m. */
export function compactRands(cents: number): string {
  const r = cents / 100;
  const abs = Math.abs(r);
  const sign = r < 0 ? "-" : "";
  if (abs >= 1_000_000) return `${sign}R${trim(abs / 1_000_000)}m`;
  if (abs >= 1_000) return `${sign}R${trim(abs / 1_000)}k`;
  return `${sign}R${Math.round(abs)}`;
}

function trim(n: number): string {
  // One decimal below 100 (R16.5k stays R16.5k, not R17k); whole numbers above.
  return n >= 100 ? Math.round(n).toString() : n.toFixed(1).replace(/\.0$/, "");
}

/** "+12%" / "-4%" / "0%". */
export function signedPct(value: number | null | undefined): string {
  if (value === null || value === undefined) return "n/a";
  const rounded = Math.round(value);
  return `${rounded > 0 ? "+" : ""}${rounded}%`;
}
