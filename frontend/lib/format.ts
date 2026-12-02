// Formatting helpers. Money is a decimal string from the API and is never converted between currencies.

export function money(amount: string | null | undefined, currency?: string | null, opts: {compact?: boolean} = {}) {
  if (amount === null || amount === undefined || amount === "") return "Unknown";
  const value = Number(amount);
  if (!Number.isFinite(value)) return amount;
  try {
    return new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en", {
      style: currency ? "currency" : "decimal", currency: currency || undefined,
      notation: opts.compact ? "compact" : "standard",
      maximumFractionDigits: opts.compact ? 1 : value % 1 === 0 ? 0 : 2,
    }).format(value);
  } catch {
    return `${currency ?? ""} ${amount}`.trim();
  }
}

export function date(value: string | null | undefined, opts: Intl.DateTimeFormatOptions = {day: "numeric", month: "short", year: "numeric"}) {
  if (!value) return "—";
  const d = value.length === 10 ? new Date(`${value}T00:00:00`) : new Date(value);
  return Number.isNaN(d.getTime()) ? value : new Intl.DateTimeFormat("en-IN", opts).format(d);
}

export function dateTime(value: string | null | undefined) {
  return date(value, {day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"});
}

export function relative(value: string | null | undefined, now = Date.now()) {
  if (!value) return "—";
  const t = new Date(value.length === 10 ? `${value}T00:00:00` : value).getTime();
  const diff = t - now;
  const abs = Math.abs(diff);
  const rtf = new Intl.RelativeTimeFormat("en", {numeric: "auto"});
  const units: [Intl.RelativeTimeFormatUnit, number][] = [["day", 86400000], ["hour", 3600000], ["minute", 60000]];
  for (const [unit, ms] of units) {
    if (abs >= ms || unit === "minute") return rtf.format(Math.round(diff / ms), unit);
  }
  return "now";
}

export function pct(numerator: number, denominator: number) {
  return denominator ? Math.round((numerator / denominator) * 100) : null;
}

/** "2026-12-02T14:30" typed in a form, read as wall-clock time in `zone`, returned as an exact ISO instant. */
export function zonedIso(local: string, zone: string) {
  const [d, t] = local.split("T");
  const [y, mo, da] = d.split("-").map(Number);
  const [h, mi] = t.split(":").map(Number);
  const guess = Date.UTC(y, mo - 1, da, h, mi);
  const offset = (instant: number) => {
    const parts = Object.fromEntries(new Intl.DateTimeFormat("en-US", {timeZone: zone, hourCycle: "h23", year: "numeric", month: "2-digit",
      day: "2-digit", hour: "2-digit", minute: "2-digit"}).formatToParts(new Date(instant)).map((p) => [p.type, p.value]));
    return (Date.UTC(+parts.year, +parts.month - 1, +parts.day, +parts.hour, +parts.minute) - instant) / 60000;
  };
  let instant = guess - offset(guess) * 60000;
  instant = guess - offset(instant) * 60000;
  return new Date(instant).toISOString();
}

/** ISO instant → "YYYY-MM-DDTHH:mm" wall-clock time in `zone`, for prefilling a datetime-local field. */
export function toLocalInput(iso: string | null, zone: string) {
  if (!iso) return "";
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-CA", {timeZone: zone, hourCycle: "h23", year: "numeric", month: "2-digit",
    day: "2-digit", hour: "2-digit", minute: "2-digit"}).formatToParts(new Date(iso)).map((x) => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}

export function inZone(iso: string | null, zone: string) {
  return iso ? new Intl.DateTimeFormat("en-IN", {timeZone: zone, day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"}).format(new Date(iso)) : "—";
}

/** plural(3, "visit") → "3 visits"; plural(1, "visit") → "1 visit". */
export const plural = (n: number, one: string, many?: string) => `${n} ${n === 1 ? one : many ?? `${one}s`}`;

export const titleCase = (s: string) => s.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
