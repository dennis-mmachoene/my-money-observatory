const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

/** "2026-03" -> "March 2026"; with short=true -> "Mar 26". */
export function monthLabel(month: string, short = false): string {
  const [y, m] = month.split("-");
  const name = MONTHS[Number(m) - 1] ?? month;
  return short ? `${name.slice(0, 3)} ${y?.slice(2)}` : `${name} ${y}`;
}

/** "2026-03-14" -> "14 Mar 2026". */
export function dayLabel(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-");
  const name = MONTHS[Number(m) - 1]?.slice(0, 3) ?? m;
  return `${Number(d)} ${name} ${y}`;
}

/** "2026-03-14T10:05:00" -> "14 Mar 2026, 10:05". */
export function dateTimeLabel(iso: string): string {
  const time = iso.slice(11, 16);
  return time ? `${dayLabel(iso)}, ${time}` : dayLabel(iso);
}

/** Months between two "YYYY-MM" values, inclusive. */
export function monthRange(from: string, to: string): string[] {
  const out: string[] = [];
  let [y, m] = from.split("-").map(Number) as [number, number];
  const [ty, tm] = to.split("-").map(Number) as [number, number];
  while (y < ty || (y === ty && m <= tm)) {
    out.push(`${y}-${String(m).padStart(2, "0")}`);
    m += 1;
    if (m > 12) {
      m = 1;
      y += 1;
    }
  }
  return out;
}
